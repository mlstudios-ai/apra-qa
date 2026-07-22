"""API contract: /api/health status logic and /api/chat SSE streaming (fakes, no real I/O)."""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessageChunk

from app.api.main import create_app
from app.core.config import Settings
from app.models.retrieval import Citation


def _settings() -> Settings:
    return Settings(_env_file=None, pinecone_api_key="x", langfuse_enabled=False)


class _FakeGraph:
    """Streams two answer tokens from `generate`, one empty routing chunk from `agent`."""

    def stream(self, graph_input, *, config, stream_mode):  # noqa: ARG002
        yield (AIMessageChunk(content="APS 110 "), {"langgraph_node": "generate"})
        yield (AIMessageChunk(content="requires CET1 4.5%."), {"langgraph_node": "generate"})
        yield (AIMessageChunk(content=""), {"langgraph_node": "agent"})  # filtered (empty)
        yield (AIMessageChunk(content="ignored"), {"langgraph_node": "retrieve"})  # filtered (node)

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
