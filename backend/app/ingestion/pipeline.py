"""Ingestion pipeline: extract -> chunk -> embed -> upsert, with an unchanged-document
skip and a versioned Pinecone namespace.

`run_ingestion` takes its I/O collaborators via `IngestDeps` so the orchestration (skip
logic, batching, record building) is unit-testable with fakes — no real Bedrock/Pinecone.
"""

import datetime
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.ingestion import chunk as chunk_mod
from app.ingestion import embed as embed_mod
from app.ingestion import extract
from app.ingestion import pinecone_store as store
from app.models.chunk import Chunk

EmbedFn = Callable[[list[str], str], list[list[float]]]


@dataclass
class IngestDeps:
    """Injected I/O collaborators."""

    index: Any
    embed: EmbedFn


@dataclass
class IngestStats:
    docs: int = 0
    skipped: int = 0
    ingested: int = 0
    chunks: int = 0
    per_doc_chunks: dict[str, int] = field(default_factory=dict)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _embed_in_batches(embed: EmbedFn, texts: list[str], batch_size: int) -> list[list[float]]:
    out: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        out.extend(embed(texts[start : start + batch_size], "search_document"))
    return out


def build_document_vectors(
    chunks: list[Chunk],
    embeddings: list[list[float]],
    doc_hash: str,
    ingested_at: str,
) -> list[store.Vector]:
    if len(chunks) != len(embeddings):
        raise ValueError(f"chunk/embedding count mismatch: {len(chunks)} != {len(embeddings)}")
    return [
        store.build_vector(c.id, e, c.to_metadata(doc_hash, ingested_at))
        for c, e in zip(chunks, embeddings, strict=True)
    ]


def build_deps(settings: Settings) -> IngestDeps:  # pragma: no cover - real I/O wiring
    pc = store.get_pinecone(settings.pinecone_api_key)
    index = store.ensure_index(
        pc,
        settings.pinecone_index_name,
        settings.embed_dimension,
        settings.pinecone_cloud,
        settings.pinecone_region,
    )
    bedrock = embed_mod.make_bedrock_client(settings.bedrock_region)

    def _embed(texts: list[str], input_type: str) -> list[list[float]]:
        return embed_mod.embed_texts(bedrock, settings.bedrock_embed_model_id, texts, input_type)

    return IngestDeps(index=index, embed=_embed)


def run_ingestion(
    settings: Settings,
    deps: IngestDeps,
    *,
    namespace: str | None = None,
    force: bool = False,
    dry_run: bool = False,
) -> IngestStats:
    ns = namespace or settings.pinecone_namespace
    files = sorted(settings.corpus_dir.glob("*.docx"))
    stats = IngestStats()
    for path in files:
        doc_id = path.stem
        text = extract.load_docx_text(path)
        doc_hash = content_hash(text)
        stats.docs += 1

        if not force and store.fetch_doc_hash(deps.index, ns, doc_id) == doc_hash:
            stats.skipped += 1
            continue

        chunks = chunk_mod.chunk_document(
            doc_id, path.name, text, settings.chunk_size, settings.chunk_overlap
        )
        embeddings = _embed_in_batches(
            deps.embed, [c.text for c in chunks], settings.embed_batch_size
        )
        vectors = build_document_vectors(chunks, embeddings, doc_hash, _now_iso())

        if not dry_run:
            store.delete_doc(deps.index, ns, doc_id)  # clear stale chunks first
            store.upsert(deps.index, ns, vectors, settings.upsert_batch_size)

        stats.ingested += 1
        stats.chunks += len(chunks)
        stats.per_doc_chunks[doc_id] = len(chunks)
    return stats


def search(
    settings: Settings,
    deps: IngestDeps,
    query: str,
    top_k: int,
    namespace: str | None = None,
) -> list[dict[str, Any]]:
    """Standalone retrieval check: embed the query and return top-k matches with metadata."""
    ns = namespace or settings.pinecone_namespace
    vector = deps.embed([query], "search_query")[0]
    result = deps.index.query(vector=vector, top_k=top_k, namespace=ns, include_metadata=True)
    matches = result.get("matches", []) if isinstance(result, dict) else result.matches
    out: list[dict[str, Any]] = []
    for m in matches:
        md = m["metadata"] if isinstance(m, dict) else m.metadata
        score = m["score"] if isinstance(m, dict) else m.score
        out.append(
            {
                "id": m["id"] if isinstance(m, dict) else m.id,
                "score": score,
                "doc_id": md.get("doc_id"),
                "standard_id": md.get("standard_id"),
                "title": md.get("title"),
                "chunk_index": md.get("chunk_index"),
                "text": md.get("text", ""),
            }
        )
    return out
