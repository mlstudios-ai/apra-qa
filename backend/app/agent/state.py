"""Typed LangGraph state (CLAUDE.md §6 — named fields only, never a loose dict).

Carries the conversation, the query under consideration, retrieved + reordered context,
the drafted answer, citations, the guardrail verdict, and the final answer + path tag.
"""

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.models.retrieval import Citation, RetrievedChunk

# The path a request took — tagged onto the trace so behaviour distribution is queryable.
Path = str  # one of: "general" | "answered" | "refused" | "guardrail_blocked"


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    query: str
    retrieved: list[RetrievedChunk]
    context: str
    draft: str
    citations: list[Citation]
    grounded: bool | None
    # Guardrail verdict detail (CLAUDE.md §7 — recorded per trace / audit).
    grounding_score: float | None
    relevance_score: float | None
    guardrail_action: str | None
    guardrail_reason: str | None
    answer: str
    path: Path


def turn_reset() -> dict[str, Any]:
    """Fresh per-turn working state — every field except the conversation itself.

    Only ``messages`` is conversational history; the rest is working state for the current
    request (citations, retrieved chunks, guardrail verdict, …). The checkpointer persists
    the whole state across turns, so without an explicit reset at the turn's entry point a
    general turn would report the previous regulatory turn's citations and guardrail scores
    in its response payload, trace metadata, and audit record. Applied by the ``agent`` node
    (the single entry point, once per turn).
    """
    return {
        "query": "",
        "retrieved": [],
        "context": "",
        "draft": "",
        "citations": [],
        "grounded": None,
        "grounding_score": None,
        "relevance_score": None,
        "guardrail_action": None,
        "guardrail_reason": None,
        "answer": "",
        "path": "",
    }
