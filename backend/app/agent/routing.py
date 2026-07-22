"""Conditional-edge routing (CLAUDE.md §6 — routing conditions in their own tested
functions, never buried in node bodies)."""

from app.agent.state import AgentState


def route_after_agent(state: AgentState) -> str:
    """Tool call → regulatory turn (retrieve); otherwise a general reply (converse)."""
    last = state["messages"][-1]
    if getattr(last, "tool_calls", None):
        return "retrieve"
    return "converse"


def route_after_retrieve(state: AgentState, threshold: float) -> str:
    """No relevant context (empty, or top score below threshold) → refuse."""
    chunks = state.get("retrieved") or []
    if not chunks or max(c.score for c in chunks) < threshold:
        return "refuse"
    return "reorder"


def route_after_generate(state: AgentState, refusal_string: str) -> str:
    """The model itself refused → refuse; else verify grounding.

    Match by prefix, not equality: models routinely append an explanation after the
    refusal sentence even when told to answer with it exactly.
    """
    if state.get("draft", "").strip().startswith(refusal_string.strip()):
        return "refuse"
    return "guardrail"


def route_after_guardrail(state: AgentState) -> str:
    """Grounded draft → cite; blocked → refuse."""
    return "cite" if state.get("grounded") else "refuse"
