"""converse node — normal, non-grounded reply for a clearly non-regulatory turn.

No retrieval, no citation. Never used to answer a regulatory question.
"""

from typing import Any

from app.agent.nodes._helpers import message_text
from app.agent.state import AgentState


def converse_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401, ARG001
    reply = message_text(state["messages"][-1])
    return {"answer": reply, "path": "general"}
