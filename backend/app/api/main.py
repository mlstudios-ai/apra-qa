"""FastAPI app — served on Lambda via the Lambda Web Adapter (§5), streaming responses.

Routes:
  GET  /api/health   — liveness + Bedrock/Pinecone reachability (the deploy smoke check).
  POST /api/session  — server-side Cognito auth exchange (§12): the browser gets a JWT +
                       a server-issued session id; the demo credentials never leave here.
  POST /api/chat     — ask the agent; streams SSE. Enforcement order (§12/§13):
                       verify JWT → global daily cap (BEFORE any model call) → session
                       quota (atomic decrement) → run the graph → record spend + audit.

Auth/quota/audit are individually disabled when unconfigured (local dev, unit tests);
Terraform configures all of them in deployed environments.
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any

import boto3
from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.agent.checkpointer import make_checkpointer
from app.agent.deps import build_deps
from app.agent.graph import build_graph
from app.api.streaming import chat_events
from app.core import quota as quota_mod
from app.core.audit import make_audit_store
from app.core.auth import AuthError, auth_enabled, verify_token
from app.core.config import Settings, get_settings
from app.core.metrics import emit_request_metrics
from app.ingestion import pinecone_store
from app.models.api import ChatRequest, DocumentOut, DocumentPassage, SessionResponse


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:  # pragma: no cover - real startup
    # Build the agent once per warm container (deps hold the Bedrock/Pinecone clients).
    if not hasattr(app.state, "graph"):
        app.state.deps = build_deps(app.state.settings)
        # DynamoDB checkpointer on Lambda (containers come and go); in-memory locally.
        app.state.graph = build_graph(
            app.state.deps, checkpointer=make_checkpointer(app.state.settings)
        )
    if not hasattr(app.state, "quota_store"):
        app.state.quota_store = quota_mod.make_quota_store(app.state.settings)
        app.state.audit_store = make_audit_store(app.state.settings)
    yield


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


def create_app(
    settings: Settings | None = None,
    *,
    graph: Any = None,
    deps: Any = None,
    quota_store: Any = None,
    audit_store: Any = None,
) -> FastAPI:
    app = FastAPI(title="APRA-QA", lifespan=_lifespan)
    app.state.settings = settings or get_settings()
    if graph is not None:  # test / injected wiring — skip the real build in lifespan
        app.state.graph = graph
        app.state.deps = deps
    if quota_store is not None or graph is not None:
        app.state.quota_store = quota_store
        app.state.audit_store = audit_store

    @app.get("/api/health")
    def health(request: Request) -> JSONResponse:
        return _health(request.app.state)

    @app.post("/api/session")
    def session(request: Request) -> Any:
        """Auto-login (§12): AdminInitiateAuth with credentials from Secrets Manager.

        Unauthenticated by design — it IS the login. Session creation is bounded by the
        global daily cap so this endpoint can't be used to spend when the demo is capped.
        """
        state = request.app.state
        settings: Settings = state.settings
        store = state.quota_store

        if store is not None:
            try:
                store.check_daily_cap()
            except quota_mod.DailyCapExceeded:
                return _error(429, "demo_limit_reached", _CAP_MESSAGE)

        token, expires_in = "", settings.session_ttl_seconds
        if auth_enabled(settings):  # pragma: no cover - real Cognito I/O
            if not settings.cognito_demo_password:
                return _error(503, "auth_unconfigured", "Demo credentials not provisioned.")
            idp = boto3.client("cognito-idp", region_name=settings.aws_region)
            resp = idp.admin_initiate_auth(
                UserPoolId=settings.cognito_user_pool_id,
                ClientId=settings.cognito_client_id,
                AuthFlow="ADMIN_USER_PASSWORD_AUTH",
                AuthParameters={
                    "USERNAME": settings.cognito_demo_username,
                    "PASSWORD": settings.cognito_demo_password,
                },
            )
            result = resp["AuthenticationResult"]
            token = result["AccessToken"]
            expires_in = int(result["ExpiresIn"])

        if store is not None:
            sq = store.create_session()
            session_id, remaining = sq.session_id, sq.remaining
        else:
            session_id, remaining = uuid.uuid4().hex, settings.session_question_quota

        return SessionResponse(
            token=token, session_id=session_id, quota_remaining=remaining, expires_in=expires_in
        )

    @app.post("/api/chat")
    def chat(
        req: ChatRequest,
        request: Request,
        authorization: Annotated[str | None, Header()] = None,
        x_auth_token: Annotated[str | None, Header()] = None,
        x_session_id: Annotated[str | None, Header()] = None,
    ) -> Any:
        state = request.app.state
        settings: Settings = state.settings
        store = state.quota_store

        # 1. Authentication (§12) — full verification on every request. The JWT rides in
        # X-Auth-Token: CloudFront OAC *owns* Authorization on a Function URL origin (it
        # replaces the viewer's value with its SigV4 signature — found live at Step 11),
        # so a Bearer token there never reaches the app. Authorization still works for
        # local / direct calls.
        if auth_enabled(settings):
            token = x_auth_token or (
                authorization.removeprefix("Bearer ")
                if authorization and authorization.startswith("Bearer ")
                else None
            )
            if not token:
                return _error(
                    401, "unauthenticated", "Missing auth token — POST /api/session first."
                )
            try:
                verify_token(token, settings)
            except AuthError:
                return _error(
                    401, "unauthenticated", "Invalid or expired token — POST /api/session again."
                )

        # 2. Global daily cap (§13) — before ANY model call. The real spend protection.
        if store is not None:
            try:
                store.check_daily_cap()
            except quota_mod.DailyCapExceeded:
                return _error(429, "demo_limit_reached", _CAP_MESSAGE)

        # 3. Session quota (§12) — atomic decrement; explicit when exhausted, never silent.
        remaining: int | None = None
        session_id = x_session_id or "local"
        if store is not None:
            if not x_session_id:
                return _error(401, "no_session", "Missing X-Session-Id — POST /api/session first.")
            try:
                remaining = store.consume_question(x_session_id)
            except quota_mod.QuotaExceeded:
                return _error(
                    429,
                    "quota_exhausted",
                    "This session's 50-question demo quota is used up. "
                    "Start a new session tomorrow — the quota resets every 24 hours.",
                )

        correlation_id = uuid.uuid4().hex
        started = time.monotonic()

        def _on_complete(final_state: dict[str, Any]) -> None:
            # 4. Post-answer accounting: estimated spend onto today's counter (§13), the
            # §17 audit record, and CloudWatch business metrics (§16). All best-effort;
            # never break the response.
            cost = quota_mod.estimate_cost_usd(req.message, final_state.get("answer", ""), settings)
            latency_ms = int((time.monotonic() - started) * 1000)
            if store is not None:
                store.record_spend(cost)
            if state.audit_store is not None:
                state.audit_store.record(
                    session_id=session_id,
                    correlation_id=correlation_id,
                    question=req.message,
                    final_state=final_state,
                    latency_ms=latency_ms,
                )
            emit_request_metrics(
                environment=settings.langfuse_environment,
                path=final_state.get("path", "unknown"),
                estimated_cost_usd=cost,
                latency_ms=latency_ms,
            )

        events = chat_events(
            state.graph,
            req.message,
            settings=settings,
            # Threads are namespaced to the session: a guessed thread_id must not let one
            # visitor read or extend another's conversation (§12).
            thread_id=f"{session_id}:{req.thread_id}",
            session_id=session_id,
            user_id=session_id,
            correlation_id=correlation_id,
            quota_remaining=remaining,
            on_complete=_on_complete,
        )
        return StreamingResponse(
            events,
            media_type="text/event-stream",
            headers={"X-Correlation-Id": correlation_id, "Cache-Control": "no-cache"},
        )

    @app.get("/api/document/{doc_id}")
    def document(
        doc_id: str,
        request: Request,
        cited: str = "",
        authorization: Annotated[str | None, Header()] = None,
        x_auth_token: Annotated[str | None, Header()] = None,
    ) -> Any:
        """The full source standard for a citation (§8) — cited chunks marked for the panel.
        Read-only over the existing index; auth-gated (no quota — it invokes no model)."""
        state = request.app.state
        settings: Settings = state.settings

        if auth_enabled(settings):
            token = x_auth_token or (
                authorization.removeprefix("Bearer ")
                if authorization and authorization.startswith("Bearer ")
                else None
            )
            if not token:
                return _error(401, "unauthenticated", "Missing auth token.")
            try:
                verify_token(token, settings)
            except AuthError:
                return _error(401, "unauthenticated", "Invalid or expired token.")

        rows = pinecone_store.fetch_doc_chunks(
            state.deps.index, settings.pinecone_namespace, doc_id
        )
        if not rows:
            return _error(404, "not_found", "That source document isn't in the corpus.")

        cited_set = {int(x) for x in cited.split(",") if x.strip().lstrip("-").isdigit()}
        passages = [
            DocumentPassage(
                text=str(r.get("text", "")),
                cited=int(r.get("chunk_index", 0)) in cited_set,
            )
            for r in rows
        ]
        first = rows[0]
        # doc_id is the Federal Register of Legislation instrument id (filename stem).
        register = (
            f"https://www.legislation.gov.au/{doc_id}/latest/text"
            if re.match(r"^F\d{4}[A-Z]\d+$", doc_id)
            else None
        )
        return DocumentOut(
            doc_id=doc_id,
            standard_id=first.get("standard_id"),
            title=first.get("title"),
            register_url=register,
            passages=passages,
        )

    return app


_CAP_MESSAGE = "Demo limit reached for today — it resets tomorrow (UTC). Thanks for trying APRA-QA!"


def _health(state: Any) -> JSONResponse:
    components: dict[str, str] = {}

    try:
        state.deps.index.describe_index_stats()
        components["pinecone"] = "ok"
    except Exception:  # noqa: BLE001 - health probe: report, don't raise
        components["pinecone"] = "error"

    try:
        boto3.client("bedrock", region_name=state.settings.bedrock_region).list_foundation_models()
        components["bedrock"] = "ok"
    except Exception:  # noqa: BLE001
        components["bedrock"] = "error"

    ok = all(v == "ok" for v in components.values())
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ok" if ok else "degraded", "components": components},
    )


app = create_app()  # uvicorn / LWA entrypoint: `app.api.main:app`
