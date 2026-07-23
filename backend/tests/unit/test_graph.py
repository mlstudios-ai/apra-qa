"""Full-graph integration — the three PLAN cases (general / answered / refused), the
guardrail-block path, and the recursion-limit guard. All via fakes; no real Bedrock/Pinecone."""

from __future__ import annotations

import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.errors import GraphRecursionError

from app.agent.deps import AgentDeps, stub_guardrail
from app.core.guardrail import GuardrailVerdict
from app.agent.graph import build_graph
from app.core.config import Settings

REFUSAL = "I don't have the information to answer this."


class _FakeChat:
    def __init__(self, message: AIMessage) -> None:
        self._message = message

    def invoke(self, messages: object) -> AIMessage:
        return self._message


class _FakeChatSeq:
    """Returns one message per call — for multiturn tests where the route changes per turn."""

    def __init__(self, messages: list[AIMessage]) -> None:
        self._messages = list(messages)

    def invoke(self, messages: object) -> AIMessage:
        return self._messages.pop(0)


class _FakeEmbedClient:
    def invoke_model(self, modelId: str, body: str) -> dict[str, Any]:  # noqa: N803
        class _B:
            def read(self) -> bytes:
                return json.dumps({"embeddings": [[0.1, 0.2, 0.3, 0.4]]}).encode()

        return {"body": _B()}


class _FakeIndex:
    def __init__(self, matches: list[dict[str, Any]]) -> None:
        self._matches = matches

    def query(
        self, vector: list[float], top_k: int, namespace: str, include_metadata: bool
    ) -> dict[str, Any]:
        return {"matches": self._matches[:top_k]}


def _tool_ai(query: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "search_regulations", "args": {"query": query}, "id": "t1"}],
    )


def _match(score: float, doc: str, idx: int, std: str | None, text: str) -> dict[str, Any]:
    return {
        "id": f"{doc}#{idx}",
        "score": score,
        "metadata": {
            "doc_id": doc,
            "chunk_index": idx,
            "standard_id": std,
            "title": std,
            "text": text,
        },
    }


def _deps(
    fast: AIMessage,
    reasoning: AIMessage,
    matches: list[dict[str, Any]],
    guardrail: Any = stub_guardrail,
) -> AgentDeps:
    return AgentDeps(
        settings=Settings(_env_file=None, pinecone_api_key="x"),
        fast_llm=_FakeChat(fast),
        reasoning_llm=_FakeChat(reasoning),
        index=_FakeIndex(matches),
        bedrock_embed_client=_FakeEmbedClient(),
        guardrail=guardrail,
    )


def _run(deps: AgentDeps, question: str, recursion_limit: int = 8) -> dict[str, Any]:
    graph = build_graph(deps)
    return graph.invoke(
        {"messages": [HumanMessage(content=question)]},
        config={"configurable": {"thread_id": "t"}, "recursion_limit": recursion_limit},
    )


def test_general_turn_converses_without_retrieval() -> None:
    deps = _deps(
        AIMessage(content="Hi! I answer questions about APRA standards."), AIMessage(content=""), []
    )
    r = _run(deps, "hello")
    assert r["path"] == "general"
    assert "APRA" in r["answer"]


def test_in_corpus_regulatory_turn_answers_with_citation() -> None:
    matches = [_match(0.72, "F0001", 7, "APS 110", "An ADI must maintain a minimum capital ratio.")]
    deps = _deps(
        _tool_ai("capital adequacy for ADIs"),
        AIMessage(content="Under APS 110, an ADI must maintain a minimum capital ratio."),
        matches,
    )
    r = _run(deps, "What are the capital requirements for ADIs?")
    assert r["path"] == "answered"
    assert r["answer"].startswith("Under APS 110")
    assert r["citations"][0].standard_id == "APS 110"


def test_out_of_corpus_regulatory_turn_refuses_on_low_score() -> None:
    # Plausible-but-out-of-corpus: top score below threshold -> refuse (the safety property).
    matches = [_match(0.22, "F9999", 0, None, "unrelated content")]
    deps = _deps(_tool_ai("register at Companies House"), AIMessage(content="whatever"), matches)
    r = _run(deps, "How do I register at Companies House?")
    assert r["path"] == "refused"
    assert r["answer"] == REFUSAL


def test_model_emitted_refusal_routes_to_refuse() -> None:
    matches = [_match(0.72, "F0001", 0, "APS 110", "some capital text")]
    deps = _deps(_tool_ai("q"), AIMessage(content=REFUSAL), matches)
    r = _run(deps, "an in-corpus-looking question the context can't answer")
    assert r["path"] == "refused"
    assert r["answer"] == REFUSAL


def test_refusal_with_trailing_explanation_still_refuses() -> None:
    # Real models append an explanation after the refusal sentence — prefix match catches it,
    # and no spurious citations are attached.
    matches = [_match(0.60, "F0001", 0, "APS 222", "unrelated related-entities text")]
    draft = REFUSAL + "\n\nThe retrieved context does not cover this topic."
    deps = _deps(_tool_ai("crypto custody rules"), AIMessage(content=draft), matches)
    r = _run(deps, "APRA rules on holding cryptocurrency?")
    assert r["path"] == "refused"
    assert r["answer"] == REFUSAL
    assert r["citations"] == []


def test_guardrail_block_refuses() -> None:
    matches = [_match(0.72, "F0001", 0, "APS 110", "capital text")]
    deps = _deps(
        _tool_ai("q"),
        AIMessage(content="a grounded-looking answer"),
        matches,
        guardrail=lambda d, c, q: GuardrailVerdict(
            grounded=False, action="GUARDRAIL_INTERVENED", reason="ungrounded:grounding"
        ),
    )
    r = _run(deps, "q")
    assert r["path"] == "guardrail_blocked"
    assert r["answer"] == REFUSAL


def test_general_turn_after_cited_turn_carries_no_stale_state() -> None:
    # Regression (found in live multiturn e2e): the checkpointer persists the whole state, so
    # a general turn after a cited regulatory turn reported the previous turn's citations in
    # its payload and trace. Per-turn working state must reset at the agent entry point.
    matches = [_match(0.72, "F0001", 7, "APS 110", "An ADI must maintain a minimum capital ratio.")]
    deps = _deps(
        _tool_ai("capital adequacy for ADIs"),
        AIMessage(content="Under APS 110, an ADI must maintain a minimum capital ratio."),
        matches,
    )
    deps.fast_llm = _FakeChatSeq(
        [_tool_ai("capital adequacy for ADIs"), AIMessage(content="Happy to help with APRA!")]
    )
    graph = build_graph(deps)
    config = {"configurable": {"thread_id": "t"}, "recursion_limit": 8}

    first = graph.invoke({"messages": [HumanMessage(content="Capital requirements?")]}, config)
    assert first["path"] == "answered"
    assert first["citations"]  # the regulatory turn cited

    second = graph.invoke({"messages": [HumanMessage(content="thanks!")]}, config)
    assert second["path"] == "general"
    assert second["citations"] == []  # nothing leaks from the previous turn
    assert second["retrieved"] == []
    assert second["grounded"] is None
    assert len(second["messages"]) > len(first["messages"])  # history itself persists


def test_recursion_limit_trips() -> None:
    # A full regulatory path is more nodes than a limit of 2 — the hard cap fires (§13).
    matches = [_match(0.72, "F0001", 0, "APS 110", "capital text")]
    deps = _deps(_tool_ai("q"), AIMessage(content="answer"), matches)
    with pytest.raises(GraphRecursionError):
        _run(deps, "q", recursion_limit=2)
