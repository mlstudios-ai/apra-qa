"""API request/response schemas (contract at the boundary, §14)."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str = Field(default="local", max_length=128)


class CitationOut(BaseModel):
    label: str
    standard_id: str | None = None
    title: str | None = None
    doc_id: str | None = None  # Federal Register id (filename stem) — opens the source doc
    chunk_indexes: list[int] = []  # which chunks were cited (highlighted in the source panel)


class DocumentPassage(BaseModel):
    text: str
    cited: bool = False
    clause: str | None = None


class DocumentOut(BaseModel):
    """GET /api/document/{doc_id} — the full source standard, cited chunks marked (§8, §17)."""

    doc_id: str
    standard_id: str | None = None
    title: str | None = None
    register_url: str | None = None  # Federal Register of Legislation (source of record)
    passages: list[DocumentPassage] = []


class ChatDone(BaseModel):
    """Terminal SSE `done` payload — the authoritative outcome after the guardrail."""

    path: str | None
    answer: str
    citations: list[CitationOut] = []
    correlation_id: str
    quota_remaining: int | None = None  # §12: remaining count shown in the UI


class SessionResponse(BaseModel):
    """POST /api/session — server-side auth exchange (§12). The demo credentials never
    leave the server; the browser receives only this."""

    token: str  # Cognito access token ("" when auth is disabled locally)
    session_id: str
    quota_remaining: int
    expires_in: int  # token lifetime, seconds
