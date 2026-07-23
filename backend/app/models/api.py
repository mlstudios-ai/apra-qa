"""API request/response schemas (contract at the boundary, §14)."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str = Field(default="local", max_length=128)


class CitationOut(BaseModel):
    label: str
    standard_id: str | None = None
    title: str | None = None


class ChatDone(BaseModel):
    """Terminal SSE `done` payload — the authoritative outcome after the guardrail."""

    path: str | None
    answer: str
    citations: list[CitationOut] = []
    correlation_id: str
