"""guardrail node — verify the drafted answer is supported by the retrieved passages,
independently of the model (CLAUDE.md §10).

The injected `deps.guardrail` runs the Bedrock contextual-grounding check (or the no-op
stub when disabled). Below-threshold => `grounded=False` => routes to `refuse`
(guardrail_blocked). Scores + action are recorded on state for the audit trail / trace.
"""

from typing import Any

from app.agent.state import AgentState


def guardrail_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    verdict = deps.guardrail(
        state.get("draft", ""),
        state.get("context", ""),
        state.get("query", ""),
    )
    return {
        "grounded": verdict.grounded,
        "grounding_score": verdict.grounding_score,
        "relevance_score": verdict.relevance_score,
        "guardrail_action": verdict.action,
        "guardrail_reason": verdict.reason,
    }
