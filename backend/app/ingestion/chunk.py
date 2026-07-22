"""Per-document chunking (CLAUDE.md §8 — correctness requirement).

Each document is split individually, so no chunk ever spans two standards. Large chunks
with overlap favour accuracy over recall economy in a regulatory domain.
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.ingestion.extract import extract_standard_id_title
from app.models.chunk import Chunk


def chunk_document(
    doc_id: str,
    source_file: str,
    doc_text: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Split one document's text into ordered, individually-tagged chunks."""
    standard_id, title = extract_standard_id_title(doc_text)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    pieces = splitter.split_text(doc_text)
    return [
        Chunk(
            id=f"{doc_id}#{index}",
            doc_id=doc_id,
            chunk_index=index,
            text=piece,
            source_file=source_file,
            standard_id=standard_id,
            title=title,
        )
        for index, piece in enumerate(pieces)
    ]
