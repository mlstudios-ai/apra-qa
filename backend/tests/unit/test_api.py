"""API contract: /api/health status logic and /api/chat SSE streaming (fakes, no real I/O)."""

import pytest
from types import SimpleNamespace

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk

from app.api.main import create_app
from app.core.config import Settings
from app.models.retrieval import Citation


def _settings() -> Settings:
    return Settings(_env_file=None, pinecone_api_key="x", langfuse_enabled=False)


class _FakeGraph:
    """Yields (mode, chunk) items: a retrieve `updates` frame (for the status event), then
    `messages` frames — two answer tokens from `generate`, an empty routing chunk, a
    non-answer node."""

    def stream(self, graph_input, *, config, stream_mode):  # noqa: ARG002
        yield ("updates", {"retrieve": {"retrieved": [1, 2, 3]}})  # -> "Found 3 …" status
        yield ("messages", (AIMessageChunk(content="APS 110 "), {"langgraph_node": "generate"}))
        yield (
            "messages",
            (AIMessageChunk(content="requires CET1 4.5%."), {"langgraph_node": "generate"}),
        )
        yield ("messages", (AIMessageChunk(content=""), {"langgraph_node": "agent"}))  # empty
        yield (
            "messages",
            (AIMessageChunk(content="ignored"), {"langgraph_node": "retrieve"}),
        )  # node

    def get_state(self, config):  # noqa: ARG002
        return SimpleNamespace(
            values={
                "path": "answered",
                "answer": "APS 110 requires CET1 4.5%.",
                "citations": [Citation(doc_id="A", standard_id="APS 110", chunk_indexes=[1])],
            }
        )


def _client(index_ok: bool = True, bedrock_ok: bool = True, monkeypatch=None):
    index = SimpleNamespace(
        describe_index_stats=(lambda: {}) if index_ok else _raise,
    )
    deps = SimpleNamespace(index=index)
    app = create_app(_settings(), graph=_FakeGraph(), deps=deps)

    if monkeypatch is not None:

        def _fake_boto(_name, **_kw):
            if bedrock_ok:
                return SimpleNamespace(list_foundation_models=lambda: {"modelSummaries": []})
            return SimpleNamespace(list_foundation_models=_raise)

        monkeypatch.setattr("app.api.main.boto3.client", _fake_boto)
    return TestClient(app)


def _raise(*_a, **_k):
    raise RuntimeError("unreachable")


def test_health_ok_when_all_components_reachable(monkeypatch) -> None:
    client = _client(monkeypatch=monkeypatch)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "components": {"pinecone": "ok", "bedrock": "ok"}}


def test_health_degraded_returns_503(monkeypatch) -> None:
    client = _client(index_ok=False, monkeypatch=monkeypatch)
    r = client.get("/api/health")
    assert r.status_code == 503
    assert r.json()["components"]["pinecone"] == "error"


def test_chat_streams_answer_tokens_then_done(monkeypatch) -> None:
    client = _client(monkeypatch=monkeypatch)
    with client.stream("POST", "/api/chat", json={"message": "capital ratios?"}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["x-correlation-id"]
        body = "".join(r.iter_text())

    # progress status streamed before the answer tokens (keeps the UI alive)
    assert "event: status" in body
    assert "Found 3 relevant passages" in body
    # answer tokens streamed (routing/empty chunks filtered out)
    assert "event: token" in body
    assert "APS 110 " in body
    assert "requires CET1 4.5%." in body
    assert "ignored" not in body
    # terminal done event carries the authoritative outcome
    assert "event: done" in body
    assert '"path": "answered"' in body
    assert "APS 110 (#1)" in body  # citation label


def test_chat_rejects_empty_message(monkeypatch) -> None:
    client = _client(monkeypatch=monkeypatch)
    r = client.post("/api/chat", json={"message": ""})
    assert r.status_code == 422


def test_emit_request_metrics_is_valid_emf(capsys: "pytest.CaptureFixture[str]") -> None:
    import json

    from app.core.metrics import NAMESPACE, emit_request_metrics

    emit_request_metrics(
        environment="dev", path="answered", estimated_cost_usd=0.0123, latency_ms=2500
    )
    line = capsys.readouterr().out.strip()
    rec = json.loads(line)  # EMF must be a bare, parseable JSON line
    assert rec["_aws"]["CloudWatchMetrics"][0]["Namespace"] == NAMESPACE
    assert rec["Environment"] == "dev" and rec["Path"] == "answered"
    assert rec["RequestCount"] == 1 and rec["EstimatedCostUSD"] == 0.0123
    names = {m["Name"] for m in rec["_aws"]["CloudWatchMetrics"][0]["Metrics"]}
    assert names == {"RequestCount", "EstimatedCostUSD", "LatencyMs"}
