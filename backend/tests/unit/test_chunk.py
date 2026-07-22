"""Chunking: per-document tagging (no cross-document contamination — §8), metadata."""

from app.ingestion.chunk import chunk_document


def test_chunks_are_tagged_to_their_own_document() -> None:
    text = "Prudential Standard APS 110 Capital Adequacy\n" + ("clause text. " * 400)
    chunks = chunk_document("F0001", "F0001.docx", text, chunk_size=500, chunk_overlap=100)

    assert len(chunks) > 1  # long doc splits into several chunks
    # Every chunk belongs to this document only — no chunk can span two standards.
    assert all(c.doc_id == "F0001" for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert all(c.id == f"F0001#{c.chunk_index}" for c in chunks)
    assert all(c.text.strip() for c in chunks)
    # standard id/title propagate to every chunk for citation.
    assert all(c.standard_id == "APS 110" for c in chunks)


def test_two_documents_never_share_a_doc_id() -> None:
    a = chunk_document("A", "A.docx", "Prudential Standard APS 110 X\n" + "a " * 300, 400, 50)
    b = chunk_document("B", "B.docx", "Prudential Standard CPS 220 Y\n" + "b " * 300, 400, 50)
    a_ids = {c.doc_id for c in a}
    b_ids = {c.doc_id for c in b}
    assert a_ids == {"A"}
    assert b_ids == {"B"}
    assert a_ids.isdisjoint(b_ids)


def test_metadata_carries_real_text_and_fields() -> None:
    chunks = chunk_document(
        "F0001", "F0001.docx", "Prudential Standard APS 110 Cap\nbody text", 2048, 400
    )
    md = chunks[0].to_metadata(content_hash="abc123", ingested_at="2026-01-01T00:00:00Z")
    assert md["text"] == chunks[0].text  # real chunk text, not a placeholder
    assert md["doc_id"] == "F0001"
    assert md["chunk_index"] == 0
    assert md["content_hash"] == "abc123"
    assert md["standard_id"] == "APS 110"
    assert md["source_file"] == "F0001.docx"
