"""Typed LangGraph state (CLAUDE.md §6 — named fields only, never a loose dict).

Carries the conversation, the query under consideration, retrieved + reordered context,
the drafted answer, citations, the guardrail verdict, and the final answer + path tag.
"""

from typing import Annotated, TypedDict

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
    grounded: bool
    # Guardrail verdict detail (CLAUDE.md §7 — recorded per trace / audit).
    grounding_score: float | None
    relevance_score: float | None
    guardrail_action: str
    guardrail_reason: str | None
    answer: str
    path: Path
