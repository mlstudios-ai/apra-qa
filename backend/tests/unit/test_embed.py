"""Embedding wrapper: request shape + response parsing (Bedrock client mocked)."""

import json
from typing import Any

from app.ingestion.embed import embed_texts


class _FakeBody:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")


class _FakeBedrock:
    def __init__(self) -> None:
        self.last_body: dict[str, Any] = {}

    def invoke_model(self, modelId: str, body: str) -> dict[str, Any]:  # noqa: N803 - boto3 name
        self.last_body = json.loads(body)
        return {"body": _FakeBody({"embeddings": [[0.1, 0.2, 0.3]]})}


def test_embed_texts_sends_input_type_and_parses_embeddings() -> None:
    client = _FakeBedrock()
    out = embed_texts(client, "cohere.embed-english-v3", ["hello"], "search_document")
    assert out == [[0.1, 0.2, 0.3]]
    assert client.last_body == {"texts": ["hello"], "input_type": "search_document"}
