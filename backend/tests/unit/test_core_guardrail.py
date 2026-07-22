"""Guardrail response parsing + the no-op stub (no real Bedrock)."""

from app.agent.deps import stub_guardrail
from app.core.guardrail import parse_guardrail_response


def _grounding_assessment(grounding: float, relevance: float, blocked: str | None = None) -> dict:
    return {
        "contextualGroundingPolicy": {
            "filters": [
                {
                    "type": "GROUNDING",
                    "score": grounding,
                    "action": "BLOCKED" if blocked == "GROUNDING" else "NONE",
                },
                {
                    "type": "RELEVANCE",
                    "score": relevance,
                    "action": "BLOCKED" if blocked == "RELEVANCE" else "NONE",
                },
            ]
        }
    }


def test_parse_grounded_pass() -> None:
    resp = {"action": "NONE", "assessments": [_grounding_assessment(0.92, 0.88)]}
    v = parse_guardrail_response(resp)
    assert v.grounded is True
    assert v.grounding_score == 0.92
    assert v.relevance_score == 0.88
    assert v.reason is None


def test_parse_ungrounded_block() -> None:
    resp = {
        "action": "GUARDRAIL_INTERVENED",
        "assessments": [_grounding_assessment(0.30, 0.85, blocked="GROUNDING")],
    }
    v = parse_guardrail_response(resp)
    assert v.grounded is False
    assert v.grounding_score == 0.30
    assert v.reason == "ungrounded:grounding"


def test_parse_denied_topic_block() -> None:
    resp = {
        "action": "GUARDRAIL_INTERVENED",
        "assessments": [{"topicPolicy": {"topics": [{"name": "advice", "action": "BLOCKED"}]}}],
    }
    v = parse_guardrail_response(resp)
    assert v.grounded is False
    assert v.reason == "denied_topic"


def test_parse_empty_response_defaults_grounded() -> None:
    v = parse_guardrail_response({})
    assert v.grounded is True
    assert v.action == "NONE"


def test_stub_is_grounded_but_marked_disabled() -> None:
    v = stub_guardrail("draft", "context", "query")
    assert v.grounded is True
    assert v.action == "DISABLED"
