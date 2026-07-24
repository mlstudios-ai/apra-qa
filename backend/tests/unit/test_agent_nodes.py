"""Individual node behaviour (pure where possible; LLM/index via fakes)."""

from types import SimpleNamespace

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.nodes.agent import agent_node
from app.agent.nodes.cite import build_citations, cite_node
from app.agent.nodes.converse import converse_node
from app.agent.nodes.generate import generate_node
from app.agent.nodes.guardrail import guardrail_node
from app.agent.nodes.refuse import refuse_node
from app.agent.nodes.reorder import reorder_node
from app.agent.nodes.retrieve import retrieve_node
from app.agent.state import AgentState, turn_reset
from app.core.guardrail import GuardrailVerdict
from app.models.retrieval import Citation, RetrievedChunk


class _FakeChat:
    def __init__(self, message: AIMessage) -> None:
        self._message = message

    def invoke(self, messages: object) -> AIMessage:
        return self._message


def _chunk(doc: str, idx: int, std: str | None = None, text: str = "t") -> RetrievedChunk:
    return RetrievedChunk(
        id=f"{doc}#{idx}", score=0.7, doc_id=doc, chunk_index=idx, text=text, standard_id=std
    )


def test_agent_node_appends_message_and_records_query() -> None:
    deps = SimpleNamespace(fast_llm=_FakeChat(AIMessage(content="hi")))
    out = agent_node({"messages": [HumanMessage(content="hello there")]}, deps)
    assert out["query"] == "hello there"
    assert out["messages"][0].content == "hi"


def test_agent_node_resets_previous_turn_working_state() -> None:
    # Regression: a general turn after a cited regulatory turn must not inherit the previous
    # turn's citations / guardrail verdict (they leaked into the done payload + trace).
    deps = SimpleNamespace(fast_llm=_FakeChat(AIMessage(content="hi")))
    stale = {
        "messages": [HumanMessage(content="hello there")],
        "citations": [Citation(doc_id="A", standard_id="APS 110", title="t", chunk_indexes=[0])],
        "retrieved": [_chunk("A", 0, "APS 110")],
        "grounded": False,
        "guardrail_action": "GUARDRAIL_INTERVENED",
    }
    out = agent_node(stale, deps)
    assert out["citations"] == []
    assert out["retrieved"] == []
    assert out["grounded"] is None  # else a later no-context refusal reads as guardrail_blocked
    assert out["guardrail_action"] is None


def test_turn_reset_covers_every_state_field_except_history() -> None:
    # Invariant: every AgentState field is either conversation history (messages) or
    # per-turn working state that must be reset. A new field failing this test must be
    # explicitly classified as one or the other.
    assert set(turn_reset()) == set(AgentState.__annotations__) - {"messages"}


def test_converse_node_returns_general_reply() -> None:
    out = converse_node({"messages": [AIMessage(content="I help with APRA standards.")]}, None)
    assert out == {"answer": "I help with APRA standards.", "path": "general"}


def test_reorder_groups_by_doc_and_orders_by_chunk_index() -> None:
    # Deliberately out of order and interleaved across two documents.
    retrieved = [
        _chunk("A", 3, "APS 110", "third"),
        _chunk("B", 0, "CPS 220", "b-zero"),
        _chunk("A", 1, "APS 110", "first"),
    ]
    context = reorder_node({"retrieved": retrieved}, None)["context"]
    a_block = context.split("[CPS 220]")[0]
    assert "[APS 110]" in a_block
    assert a_block.index("first") < a_block.index("third")  # chunk order restored


def test_generate_node_drafts_from_context() -> None:
    deps = SimpleNamespace(reasoning_llm=_FakeChat(AIMessage(content="  APS 110 requires ...  ")))
    out = generate_node({"context": "ctx", "query": "q"}, deps)
    assert out["draft"] == "APS 110 requires ..."


def test_guardrail_node_applies_injected_check() -> None:
    verdict = GuardrailVerdict(
        grounded=False,
        grounding_score=0.2,
        relevance_score=0.9,
        action="GUARDRAIL_INTERVENED",
        reason="ungrounded:grounding",
    )
    deps = SimpleNamespace(guardrail=lambda draft, context, query: verdict)
    out = guardrail_node({"draft": "x", "context": "ctx", "query": "q"}, deps)
    assert out["grounded"] is False
    assert out["grounding_score"] == 0.2
    assert out["guardrail_action"] == "GUARDRAIL_INTERVENED"
    assert out["guardrail_reason"] == "ungrounded:grounding"


def test_build_citations_one_per_doc_with_sorted_indexes() -> None:
    cites = build_citations(
        [_chunk("A", 3, "APS 110"), _chunk("A", 1, "APS 110"), _chunk("B", 0, "CPS 220")]
    )
    by_doc = {c.doc_id: c for c in cites}
    assert by_doc["A"].standard_id == "APS 110"
    assert by_doc["A"].chunk_indexes == [1, 3]
    assert by_doc["A"].label() == "APS 110 (#1, #3)"


def test_cite_node_sets_answered_path() -> None:
    out = cite_node({"draft": "answer", "retrieved": [_chunk("A", 0, "APS 110")]}, None)
    assert out["path"] == "answered"
    assert out["answer"] == "answer"
    assert out["citations"][0].standard_id == "APS 110"
    assert "messages" not in out  # no pending tool call → nothing to close


def _tool_call_msg(*call_ids: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": "search_regulations", "args": {"query": "q"}, "id": i, "type": "tool_call"}
            for i in (call_ids or ("call_1",))
        ],
    )


def test_cite_node_closes_tool_loop_with_answer() -> None:
    state = {
        "draft": "answer",
        "retrieved": [_chunk("A", 0, "APS 110")],
        "messages": [_tool_call_msg()],
    }
    out = cite_node(state, None)
    (tool_msg,) = out["messages"]
    assert isinstance(tool_msg, ToolMessage)
    assert tool_msg.tool_call_id == "call_1"
    assert tool_msg.content == "answer"


def test_refuse_node_distinguishes_no_context_from_guardrail_block() -> None:
    deps = SimpleNamespace(
        settings=SimpleNamespace(refusal_string="I don't have the information to answer this.")
    )
    no_ctx = refuse_node({}, deps)
    assert no_ctx["path"] == "refused"
    assert no_ctx["answer"] == "I don't have the information to answer this."
    assert "messages" not in no_ctx  # no pending tool call → nothing to close
    blocked = refuse_node({"grounded": False}, deps)
    assert blocked["path"] == "guardrail_blocked"


def test_refuse_node_closes_tool_loop_with_refusal() -> None:
    deps = SimpleNamespace(
        settings=SimpleNamespace(refusal_string="I don't have the information to answer this.")
    )
    out = refuse_node({"messages": [_tool_call_msg("call_9")]}, deps)
    (tool_msg,) = out["messages"]
    assert isinstance(tool_msg, ToolMessage)
    assert tool_msg.tool_call_id == "call_9"
    assert tool_msg.content == "I don't have the information to answer this."


def test_cite_node_answers_every_parallel_tool_call() -> None:
    # Regression (live): the model may emit several search_regulations calls in one turn.
    # Leaving any unanswered poisons the thread — Bedrock rejects all subsequent turns
    # ("Expected toolResult blocks ... for the following Ids").
    state = {
        "draft": "answer",
        "retrieved": [_chunk("A", 0, "APS 110")],
        "messages": [_tool_call_msg("call_1", "call_2")],
    }
    out = cite_node(state, None)
    assert [m.tool_call_id for m in out["messages"]] == ["call_1", "call_2"]
    assert all(m.content == "answer" for m in out["messages"])


def test_refuse_node_answers_every_parallel_tool_call() -> None:
    deps = SimpleNamespace(
        settings=SimpleNamespace(refusal_string="I don't have the information to answer this.")
    )
    out = refuse_node({"messages": [_tool_call_msg("call_1", "call_2")]}, deps)
    assert [m.tool_call_id for m in out["messages"]] == ["call_1", "call_2"]


def test_pending_ids_skip_already_answered_calls() -> None:
    from app.agent.nodes._helpers import pending_tool_call_ids

    messages = [_tool_call_msg("call_1", "call_2"), ToolMessage(content="r", tool_call_id="call_1")]
    assert pending_tool_call_ids(messages) == ["call_2"]


def test_agent_node_heals_thread_with_dangling_tool_call() -> None:
    # A crash between tool call and tool result leaves the persisted thread malformed;
    # the agent must repair its LLM view (never the checkpoint) so the thread recovers.
    class _CapturingChat:
        def __init__(self) -> None:
            self.seen: list[object] = []

        def invoke(self, messages: list) -> AIMessage:  # type: ignore[type-arg]
            self.seen = list(messages)
            return AIMessage(content="recovered")

    llm = _CapturingChat()
    poisoned = [
        HumanMessage(content="q1"),
        _tool_call_msg("call_1", "call_2"),
        ToolMessage(content="partial", tool_call_id="call_1"),  # call_2 dangling
        HumanMessage(content="q2"),
    ]
    out = agent_node({"messages": poisoned}, SimpleNamespace(fast_llm=llm))
    assert out["messages"][0].content == "recovered"
    tool_results = {m.tool_call_id for m in llm.seen if isinstance(m, ToolMessage)}
    assert tool_results == {"call_1", "call_2"}  # LLM saw a well-formed history
    synthetic = [m for m in llm.seen if isinstance(m, ToolMessage) and m.tool_call_id == "call_2"]
    assert llm.seen.index(synthetic[0]) == llm.seen.index(poisoned[1]) + 1  # right after its AI msg


def test_retrieve_node_refuses_on_input_guardrail_intervention() -> None:
    # §10 split: advice-seeking is screened on the QUESTION, before any retrieval or
    # model spend. The refuse-shaped update routes to guardrail_blocked.
    from app.core.guardrail import GuardrailVerdict

    deps = SimpleNamespace(
        input_guardrail=lambda q: GuardrailVerdict(
            grounded=False, action="GUARDRAIL_INTERVENED", reason="denied_topic"
        ),
        index=None,  # retrieval must never be reached
    )
    # The guardrail must see the ORIGINAL advice-framed message, not a condensed query.
    captured = {}

    def screen(text: str) -> "GuardrailVerdict":
        captured["text"] = text
        return GuardrailVerdict(
            grounded=False, action="GUARDRAIL_INTERVENED", reason="denied_topic"
        )

    deps.input_guardrail = screen
    out = retrieve_node(
        {"messages": [HumanMessage(content="should my bank hold more than APS 110 requires?")]},
        deps,
    )
    assert captured["text"] == "should my bank hold more than APS 110 requires?"
    assert out["retrieved"] == []
    assert out["grounded"] is False
    assert out["guardrail_reason"] == "input:denied_topic"


def test_retrieve_node_skips_screen_when_unconfigured() -> None:
    # None => no input screening (local fallback) — retrieval proceeds (fails here on the
    # fake index sentinel, proving it got past the screen).
    deps = SimpleNamespace(
        input_guardrail=None,
        index=None,
        bedrock_embed_client=None,
        settings=SimpleNamespace(
            bedrock_embed_model_id="m", pinecone_namespace="v1", retrieval_top_k=1
        ),
    )
    try:
        retrieve_node({"messages": [HumanMessage(content="q")]}, deps)
    except AttributeError:
        pass  # reached retrieve_chunks with the None index — screen was skipped


def test_make_guardrail_stubs_grounding_when_check_disabled() -> None:
    # User decision 2026-07-24: grounding check off by default; input screening unaffected.
    from app.agent.deps import _make_guardrail
    from app.core.config import Settings

    s = Settings(_env_file=None, grounding_check_enabled=False, bedrock_guardrail_id="g")
    verdict = _make_guardrail(s)("any draft", "any context", "any query")
    assert verdict.grounded is True and verdict.action == "DISABLED"
