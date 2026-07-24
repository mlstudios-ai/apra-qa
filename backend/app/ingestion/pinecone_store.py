"""Pinecone serverless access: index lifecycle, per-document hash lookup, upsert, delete.

Serverless indexes don't support delete-by-metadata-filter, so a document's chunks are
removed by listing ids under the `<doc_id>#` prefix and deleting those.
"""

import time
from typing import Any

from pinecone import Pinecone, ServerlessSpec

from app.models.chunk import MetadataValue

Vector = dict[str, Any]


def get_pinecone(api_key: str) -> Pinecone:  # pragma: no cover - real connection
    return Pinecone(api_key=api_key)


def ensure_index(  # pragma: no cover - real connection
    pc: Pinecone,
    name: str,
    dimension: int,
    cloud: str,
    region: str,
    metric: str = "cosine",
) -> Any:  # noqa: ANN401 - pinecone Index is untyped
    """Create the index if absent (idempotent), wait until ready, return the handle."""
    existing = {idx["name"] for idx in pc.list_indexes()}
    if name not in existing:
        pc.create_index(
            name=name,
            dimension=dimension,
            metric=metric,
            spec=ServerlessSpec(cloud=cloud, region=region),
        )
        while not pc.describe_index(name).status["ready"]:  # pragma: no cover
            time.sleep(1)
    return pc.Index(name)


def fetch_doc_hash(index: Any, namespace: str, doc_id: str) -> str | None:  # noqa: ANN401
    """Return the stored content_hash for a document (from its chunk 0), or None."""
    result = index.fetch(ids=[f"{doc_id}#0"], namespace=namespace)
    vectors = result.vectors if hasattr(result, "vectors") else result["vectors"]
    vector = vectors.get(f"{doc_id}#0")
    if vector is None:
        return None
    metadata = vector["metadata"] if isinstance(vector, dict) else vector.metadata
    value = metadata.get("content_hash")
    return str(value) if value is not None else None


def delete_doc(index: Any, namespace: str, doc_id: str) -> None:  # noqa: ANN401
    """Delete all chunks for a document by id prefix (serverless-compatible).

    ``index.list`` pages yield plain id strings in older pinecone SDKs but ``ListItem``
    objects in current ones — coerce either to the id string, or ``delete`` fails with
    a JSON serialization error (hit live at Step 10's force re-ingest; the path is never
    exercised by a fresh ingest).
    """
    ids: list[str] = []
    for page in index.list(prefix=f"{doc_id}#", namespace=namespace):
        ids.extend(str(getattr(item, "id", item)) for item in page)
    if ids:
        index.delete(ids=ids, namespace=namespace)


def fetch_doc_chunks(index: Any, namespace: str, doc_id: str) -> list[dict[str, Any]]:  # noqa: ANN401
    """Return all chunks for a document, ordered by chunk_index, with metadata.

    Powers the source-document panel (§8): render the full ingested standard in order and
    highlight the chunks an answer cited. Reads the existing index — no re-extraction.
    """
    ids: list[str] = []
    for page in index.list(prefix=f"{doc_id}#", namespace=namespace):
        ids.extend(str(getattr(item, "id", item)) for item in page)
    if not ids:
        return []

    rows: list[dict[str, Any]] = []
    # Pinecone fetch caps at ~1000 ids per call.
    for start in range(0, len(ids), 1000):
        result = index.fetch(ids=ids[start : start + 1000], namespace=namespace)
        vectors = result.vectors if hasattr(result, "vectors") else result["vectors"]
        for vec in vectors.values():
            md = vec["metadata"] if isinstance(vec, dict) else vec.metadata
            rows.append(dict(md))
    rows.sort(key=lambda m: int(m.get("chunk_index", 0)))
    return rows


def build_vector(
    chunk_id: str,
    values: list[float],
    metadata: dict[str, MetadataValue],
) -> Vector:
    return {"id": chunk_id, "values": values, "metadata": metadata}


def upsert(index: Any, namespace: str, vectors: list[Vector], batch_size: int) -> None:  # noqa: ANN401
    for start in range(0, len(vectors), batch_size):
        index.upsert(vectors=vectors[start : start + batch_size], namespace=namespace)
