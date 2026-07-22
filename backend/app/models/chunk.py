"""Typed schema for a corpus chunk and its Pinecone metadata (CLAUDE.md §8, §14)."""

from pydantic import BaseModel, Field

# Pinecone metadata values must be str / number / bool / list[str].
MetadataValue = str | int | float | bool | list[str]


class Chunk(BaseModel):
    """One retrievable chunk. `id` is deterministic (`<doc_id>#<index>`) so re-ingesting a
    document overwrites its own chunks rather than duplicating them."""

    id: str
    doc_id: str
    chunk_index: int = Field(ge=0)
    text: str
    source_file: str
    standard_id: str | None = None
    title: str | None = None

    def to_metadata(self, content_hash: str, ingested_at: str) -> dict[str, MetadataValue]:
        """Build the Pinecone metadata payload. Carries the REAL chunk text (the notebook
        stored a placeholder), plus doc_id, chunk_index, provenance, and the content hash
        used for the unchanged-document skip."""
        md: dict[str, MetadataValue] = {
            "text": self.text,
            "doc_id": self.doc_id,
            "chunk_index": self.chunk_index,
            "source_file": self.source_file,
            "content_hash": content_hash,
            "ingested_at": ingested_at,
        }
        if self.standard_id:
            md["standard_id"] = self.standard_id
        if self.title:
            md["title"] = self.title
        return md
