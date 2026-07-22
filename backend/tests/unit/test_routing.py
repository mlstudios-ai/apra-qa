"""Conditional-edge routing functions."""

from langchain_core.messages import AIMessage

from app.agent.routing import (
    route_after_agent,
    route_after_generate,
    route_after_guardrail,
    route_after_retrieve,
)
from app.models.retrieval import RetrievedChunk


def _chunk(score: float) -> RetrievedChunk:
    return RetrievedChunk(id="d#0", score=score, doc_id="d", chunk_index=0, text="t")


def test_route_after_agent_tool_call_goes_to_retrieve() -> None:
    ai = AIMessage(
        content="", tool_calls=[{"name": "search_regulations", "args": {"query": "x"}, "id": "1"}]
    )
    assert route_after_agent({"messages": [ai]}) == "retrieve"


def test_route_after_agent_no_tool_goes_to_converse() -> None:
    assert route_after_agent({"messages": [AIMessage(content="hi")]}) == "converse"


def test_route_after_retrieve_refuses_on_empty_or_low_score() -> None:
    assert route_after_retrieve({"retrieved": []}, threshold=0.45) == "refuse"
    assert route_after_retrieve({"retrieved": [_chunk(0.30)]}, threshold=0.45) == "refuse"


def test_route_after_retrieve_proceeds_on_high_score() -> None:
    assert route_after_retrieve({"retrieved": [_chunk(0.70)]}, threshold=0.45) == "reorder"


def test_route_after_generate_refusal_string_refuses() -> None:
    s = "I don't have the information to answer this."
    assert route_after_generate({"draft": s}, refusal_string=s) == "refuse"
    assert route_after_generate({"draft": "APS 110 says ..."}, refusal_string=s) == "guardrail"


def test_route_after_guardrail() -> None:
    assert route_after_guardrail({"grounded": True}) == "cite"
    assert route_after_guardrail({"grounded": False}) == "refuse"
