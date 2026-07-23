"""Bedrock Guardrail invocation (CLAUDE.md §10).

Verifies the drafted answer is supported by the retrieved passages *independently of the
model* — the prompt asks the model to stay in context; this checks that it did. Applied to
generation only (contextual grounding is the priciest guardrail feature; §10).

The wire call lives in `apply_guardrail` (real I/O); `parse_guardrail_response` is a pure
function so the score/verdict mapping is unit-tested without Bedrock.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GuardrailVerdict:
    """Outcome of a guardrail check, carried onto state for the audit trail + trace."""

    grounded: bool
    grounding_score: float | None = None
    relevance_score: float | None = None
    action: str = "NONE"  # NONE | GUARDRAIL_INTERVENED | DISABLED
    reason: str | None = None  # which policy blocked, when intervened


def _intervention_reason(assessment: dict[str, Any]) -> str | None:
    """Which policy caused a block — recorded so a refusal's cause is auditable."""
    if assessment.get("topicPolicy"):
        return "denied_topic"
    if assessment.get("contentPolicy"):
        return "prompt_attack"
    if assessment.get("sensitiveInformationPolicy"):
        return "pii"
    cg = assessment.get("contextualGroundingPolicy", {})
    for f in cg.get("filters", []):
        if f.get("action") == "BLOCKED":
            return f"ungrounded:{str(f.get('type', '')).lower()}"
    return None


def parse_guardrail_response(resp: dict[str, Any]) -> GuardrailVerdict:
    """Map an `apply_guardrail` response to a verdict. Pure — unit-tested."""
    action = resp.get("action", "NONE")
    grounding: float | None = None
    relevance: float | None = None
    reason: str | None = None
    for assessment in resp.get("assessments", []):
        cg = assessment.get("contextualGroundingPolicy", {})
        for f in cg.get("filters", []):
            if f.get("type") == "GROUNDING":
                grounding = f.get("score")
            elif f.get("type") == "RELEVANCE":
                relevance = f.get("score")
        if reason is None:
            reason = _intervention_reason(assessment)
    grounded = action != "GUARDRAIL_INTERVENED"
    return GuardrailVerdict(
        grounded=grounded,
        grounding_score=grounding,
        relevance_score=relevance,
        action=action,
        reason=None if grounded else reason,
    )


def apply_guardrail(  # pragma: no cover - real Bedrock I/O
    client: Any,
    guardrail_id: str,
    guardrail_version: str,
    *,
    draft: str,
    passages: str,
    query: str,
) -> GuardrailVerdict:
    """Run the contextual-grounding check on a drafted answer.

    The draft is the content to guard; the retrieved passages are the grounding source; the
    query drives the relevance check. `source=OUTPUT` scopes the check to generation.
    """
    resp = client.apply_guardrail(
        guardrailIdentifier=guardrail_id,
        guardrailVersion=guardrail_version,
        source="OUTPUT",
        content=[
            {"text": {"text": draft, "qualifiers": ["guard_content"]}},
            {"text": {"text": passages, "qualifiers": ["grounding_source"]}},
            {"text": {"text": query, "qualifiers": ["query"]}},
        ],
    )
    return parse_guardrail_response(resp)


def apply_input_guardrail(
    client: Any, guardrail_id: str, version: str, *, query: str
) -> GuardrailVerdict:  # pragma: no cover - thin wire call; parse is unit-tested
    """Screen the USER QUESTION (source=INPUT): denied advice topics, prompt attacks,
    PII masking. Runs before retrieval — an intervention refuses without any model or
    retrieval spend."""
    resp = client.apply_guardrail(
        guardrailIdentifier=guardrail_id,
        guardrailVersion=version,
        source="INPUT",
        content=[{"text": {"text": query}}],
    )
    return parse_guardrail_response(resp)
