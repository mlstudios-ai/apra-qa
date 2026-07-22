"""Tracing helpers — the pure parts (enable gate + outcome metadata). No real Langfuse."""

from types import SimpleNamespace

from app.core.config import Settings
from app.core.tracing import outcome_metadata, tracing_enabled


def _settings(**over: object) -> Settings:
    base = dict(langfuse_enabled=True, langfuse_public_key="pk", langfuse_secret_key="sk")
    base.update(over)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


def test_tracing_enabled_requires_flag_and_keys() -> None:
    assert tracing_enabled(_settings()) is True
    assert tracing_enabled(_settings(langfuse_enabled=False)) is False
    assert tracing_enabled(_settings(langfuse_public_key="")) is False
    assert tracing_enabled(_settings(langfuse_secret_key="")) is False


def test_outcome_metadata_records_path_scores_and_chunk_ids() -> None:
    result = {
        "path": "answered",
        "grounding_score": 0.9,
        "relevance_score": 0.8,
        "guardrail_action": "NONE",
        "guardrail_reason": None,
        "retrieved": [SimpleNamespace(id="D#0"), SimpleNamespace(id="D#1")],
    }
    meta = outcome_metadata(result)
    assert meta["path"] == "answered"
    assert meta["grounding_score"] == 0.9
    assert meta["retrieved_chunk_ids"] == ["D#0", "D#1"]


def test_outcome_metadata_tolerates_missing_fields() -> None:
    meta = outcome_metadata({})
    assert meta["path"] is None
    assert meta["retrieved_chunk_ids"] == []
