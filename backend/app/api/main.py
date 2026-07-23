"""FastAPI app — served on Lambda via the Lambda Web Adapter (§5), streaming responses.

Routes:
  GET  /api/health  — liveness + Bedrock/Pinecone reachability (the deploy smoke check).
  POST /api/chat    — ask the agent; streams answer tokens as SSE, then a terminal `done`.

Auth (Cognito) and quotas land at Step 11; this step is the local, streaming service.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import boto3
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.agent.checkpointer import make_checkpointer
from app.agent.deps import build_deps
from app.agent.graph import build_graph
from app.api.streaming import chat_events
from app.core.config import Settings, get_settings
from app.models.api import ChatRequest


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:  # pragma: no cover - real startup
    # Build the agent once per warm container (deps hold the Bedrock/Pinecone clients).
    if not hasattr(app.state, "graph"):
        app.state.deps = build_deps(app.state.settings)
        # DynamoDB checkpointer on Lambda (containers come and go); in-memory locally.
        app.state.graph = build_graph(
            app.state.deps, checkpointer=make_checkpointer(app.state.settings)
        )
    yield


def create_app(settings: Settings | None = None, *, graph: Any = None, deps: Any = None) -> FastAPI:
    app = FastAPI(title="APRA-QA", lifespan=_lifespan)
    app.state.settings = settings or get_settings()
    if graph is not None:  # test / injected wiring — skip the real build in lifespan
        app.state.graph = graph
        app.state.deps = deps

    @app.get("/api/health")
    def health(request: Request) -> JSONResponse:
        return _health(request.app.state)

    @app.post("/api/chat")
    def chat(req: ChatRequest, request: Request) -> StreamingResponse:
        state = request.app.state
        correlation_id = uuid.uuid4().hex
        events = chat_events(
            state.graph,
            req.message,
            settings=state.settings,
            thread_id=req.thread_id,
            session_id=req.thread_id,  # Cognito session identity arrives at Step 11
            user_id="local",
            correlation_id=correlation_id,
        )
        return StreamingResponse(
            events,
            media_type="text/event-stream",
            headers={"X-Correlation-Id": correlation_id, "Cache-Control": "no-cache"},
        )

    return app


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
