"""Pipeline orchestration: content-hash skip (no-op re-run), force, dry-run, search.

Uses an in-memory FakeIndex + a fake embedder so the logic is exercised without real
Bedrock/Pinecone (the real run is the Step-4 live verification).
"""

# FakeIndex defines a method named `list` (to mirror the Pinecone API), which shadows the
# builtin at class-body scope; deferring annotation evaluation avoids `list[str]` failing.
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import docx
import pytest

from app.core.config import Settings
from app.ingestion.pipeline import (
    IngestDeps,
    build_document_vectors,
    run_ingestion,
    search,
)
from app.models.chunk import Chunk


class FakeIndex:
    """Minimal in-memory stand-in for a Pinecone serverless index."""

    def __init__(self) -> None:
        self.data: dict[str, dict[str, dict[str, Any]]] = {}

    def fetch(self, ids: list[str], namespace: str) -> dict[str, Any]:
        ns = self.data.get(namespace, {})
        return {"vectors": {i: ns[i] for i in ids if i in ns}}

    def list(self, prefix: str, namespace: str) -> Iterator[list[str]]:
        ns = self.data.get(namespace, {})
        matching = [i for i in ns if i.startswith(prefix)]
        if matching:
            yield matching

    def delete(self, ids: list[str], namespace: str) -> None:
        ns = self.data.setdefault(namespace, {})
        for i in ids:
            ns.pop(i, None)

    def upsert(self, vectors: list[dict[str, Any]], namespace: str) -> None:
        ns = self.data.setdefault(namespace, {})
        for v in vectors:
            ns[v["id"]] = {"values": v["values"], "metadata": v["metadata"]}

    def query(
        self, vector: list[float], top_k: int, namespace: str, include_metadata: bool
    ) -> dict[str, Any]:
        ns = self.data.get(namespace, {})
        matches = [
            {"id": i, "score": 0.9, "metadata": v["metadata"]} for i, v in list(ns.items())[:top_k]
        ]
        return {"matches": matches}


def _fake_embed(texts: list[str], input_type: str) -> list[list[float]]:
    # Deterministic, dimensionality irrelevant to the fake index.
    return [[float(len(t)), float(input_type == "search_query")] for t in texts]


def _settings(corpus: Path) -> Settings:
    return Settings(_env_file=None, corpus_dir=corpus, pinecone_api_key="test")


def test_first_run_ingests_all_then_reingest_is_noop(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    deps = IngestDeps(index=FakeIndex(), embed=_fake_embed)

    first = run_ingestion(settings, deps)
    assert first.docs == 2
    assert first.ingested == 2
    assert first.skipped == 0
    assert first.chunks >= 2

    # The safety property for ingestion: an unchanged re-run is a no-op (content-hash skip).
    second = run_ingestion(settings, deps)
    assert second.docs == 2
    assert second.ingested == 0
    assert second.skipped == 2


def test_changed_document_is_reingested(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    deps = IngestDeps(index=FakeIndex(), embed=_fake_embed)
    run_ingestion(settings, deps)

    # Rewrite one document's content.
    doc = docx.Document()
    doc.add_paragraph("Prudential Standard CPS 220 Risk Management")
    doc.add_paragraph("Completely different body content now.")
    doc.save(str(fixture_corpus / "F0002.docx"))

    stats = run_ingestion(settings, deps)
    assert stats.ingested == 1  # only the changed doc
    assert stats.skipped == 1


def test_force_reingests_everything(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    deps = IngestDeps(index=FakeIndex(), embed=_fake_embed)
    run_ingestion(settings, deps)
    forced = run_ingestion(settings, deps, force=True)
    assert forced.ingested == 2
    assert forced.skipped == 0


def test_dry_run_does_not_write(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    index = FakeIndex()
    deps = IngestDeps(index=index, embed=_fake_embed)
    stats = run_ingestion(settings, deps, dry_run=True)
    assert stats.ingested == 2
    assert index.data == {}  # nothing upserted


def test_namespace_isolation(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    index = FakeIndex()
    deps = IngestDeps(index=index, embed=_fake_embed)
    run_ingestion(settings, deps, namespace="v1")
    # v2 starts empty, so everything ingests there too (namespaces are independent).
    stats = run_ingestion(settings, deps, namespace="v2")
    assert stats.ingested == 2
    assert set(index.data) == {"v1", "v2"}


def test_search_returns_metadata_with_real_text(fixture_corpus: Path) -> None:
    settings = _settings(fixture_corpus)
    deps = IngestDeps(index=FakeIndex(), embed=_fake_embed)
    run_ingestion(settings, deps)

    results = search(settings, deps, "capital adequacy for ADIs", top_k=5)
    assert results
    assert all(r["text"] for r in results)
    assert {r["doc_id"] for r in results} <= {"F0001", "F0002"}


def test_build_document_vectors_rejects_count_mismatch() -> None:
    chunk = Chunk(id="A#0", doc_id="A", chunk_index=0, text="x", source_file="A.docx")
    with pytest.raises(ValueError, match="mismatch"):
        build_document_vectors([chunk], [], "hash", "2026-01-01T00:00:00Z")


def test_delete_doc_coerces_list_items_to_ids() -> None:
    # Current pinecone SDKs yield ListItem objects from index.list(); older ones yield
    # strings. delete must receive plain ids either way (live failure at Step 10).
    from types import SimpleNamespace

    from app.ingestion.pinecone_store import delete_doc

    class _FakeIndex:
        def __init__(self) -> None:
            self.deleted: list[str] = []

        def list(self, prefix: str, namespace: str):
            yield [SimpleNamespace(id="D#0"), SimpleNamespace(id="D#1")]  # object form
            yield ["D#2"]  # legacy string form

        def delete(self, ids: list[str], namespace: str) -> None:
            self.deleted = ids

    index = _FakeIndex()
    delete_doc(index, "v1", "D")
    assert index.deleted == ["D#0", "D#1", "D#2"]
