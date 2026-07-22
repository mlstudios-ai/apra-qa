"""guardrail node — verify the drafted answer is supported by the retrieved passages,
independently of the model (CLAUDE.md §10).

Step 5 uses a pass-through stub injected via deps; the real Bedrock contextual-grounding
check is wired at Step 7. Below-threshold routes to `refuse` (guardrail_blocked).
"""

from typing import Any

from app.agent.state import AgentState


def guardrail_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    grounded = deps.guardrail(state.get("draft", ""), state.get("retrieved", []))
    return {"grounded": grounded}
