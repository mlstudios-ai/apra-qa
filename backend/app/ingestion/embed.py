"""Bedrock (Cohere) embeddings.

cohere.embed-english-v3 needs an input_type: "search_document" when embedding corpus
chunks, "search_query" when embedding a user query — using the right one materially
affects retrieval quality.
"""

import json
from typing import Any

import boto3


def make_bedrock_client(region: str) -> Any:  # noqa: ANN401  # pragma: no cover
    return boto3.client("bedrock-runtime", region_name=region)


def embed_texts(
    client: Any,  # noqa: ANN401
    model_id: str,
    texts: list[str],
    input_type: str,
) -> list[list[float]]:
    """Embed a batch of texts. Caller batches within the model's per-request limit."""
    body = json.dumps({"texts": texts, "input_type": input_type})
    response = client.invoke_model(modelId=model_id, body=body)
    payload = json.loads(response["body"].read())
    embeddings: list[list[float]] = payload["embeddings"]
    return embeddings
