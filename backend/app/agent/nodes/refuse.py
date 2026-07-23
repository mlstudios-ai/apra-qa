"""refuse node — return the fixed refusal string.

Taken when retrieval finds no relevant context OR the guardrail blocks an ungrounded
draft. A first-class path, not an error (CLAUDE.md §6).
"""

from typing import Any

from langchain_core.messages import ToolMessage

from app.agent.nodes._helpers import pending_tool_call_ids
from app.agent.state import AgentState


def refuse_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    # grounded is set False only by a guardrail block; unset means no-context refusal.
    blocked = state.get("grounded") is False
    answer = deps.settings.refusal_string
    out: dict[str, Any] = {
        "answer": answer,
        "citations": [],
        "path": "guardrail_blocked" if blocked else "refused",
    }
    # refuse is only reached on a regulatory turn (post tool-call), so close the tool loop
    # here too — every pending call, or the dangling tool_use breaks all following turns.
    pending = pending_tool_call_ids(state.get("messages", []))
    if pending:
        out["messages"] = [ToolMessage(content=answer, tool_call_id=i) for i in pending]
    return out
