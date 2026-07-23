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
    quota_remaining: int | None = None  # §12: remaining count shown in the UI


class SessionResponse(BaseModel):
    """POST /api/session — server-side auth exchange (§12). The demo credentials never
    leave the server; the browser receives only this."""

    token: str  # Cognito access token ("" when auth is disabled locally)
    session_id: str
    quota_remaining: int
    expires_in: int  # token lifetime, seconds
