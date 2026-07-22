"""Retrieval + citation schemas carried through the agent graph (typed, never a dict)."""

from pydantic import BaseModel


class RetrievedChunk(BaseModel):
    """A chunk returned from vector search, with its similarity score."""

    id: str
    score: float
    doc_id: str
    chunk_index: int
    text: str
    standard_id: str | None = None
    title: str | None = None


class Citation(BaseModel):
    """A source attached to a grounded answer: the standard and the chunks used."""

    doc_id: str
    standard_id: str | None = None
    title: str | None = None
    chunk_indexes: list[int] = []

    def label(self) -> str:
        base = self.standard_id or self.doc_id
        clauses = ", ".join(f"#{i}" for i in self.chunk_indexes)
        return f"{base} ({clauses})" if clauses else base
