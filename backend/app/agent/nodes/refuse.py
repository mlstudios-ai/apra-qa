"""refuse node — return the fixed refusal string.

Taken when retrieval finds no relevant context OR the guardrail blocks an ungrounded
draft. A first-class path, not an error (CLAUDE.md §6).
"""

from typing import Any

from app.agent.state import AgentState


def refuse_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    # grounded is set False only by a guardrail block; unset means no-context refusal.
    blocked = state.get("grounded") is False
    return {
        "answer": deps.settings.refusal_string,
        "citations": [],
        "path": "guardrail_blocked" if blocked else "refused",
    }
