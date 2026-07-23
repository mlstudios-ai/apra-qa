"""Langfuse tracing (CLAUDE.md §7).

One trace per request, one span per graph node — via the LangChain callback handler passed
on the graph invocation. Tokens / latency / cost are captured automatically; session_id,
user_id, a correlation_id, and the outcome (path, guardrail scores, retrieved chunk ids)
are attached so behaviour distribution is queryable.

Lambda gotcha (§7): the SDK batches and sends asynchronously, and Lambda freezes the
execution environment on return — buffered events are lost. So we `flush()` in a `finally`
on every request. This must be verified under a cold start at deploy (Step 10); it fails
silently otherwise.

The correlation_id ties the trace to the structured logs and the audit record (§16).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)

_client: Any = None


class _DropDetachNoise(logging.Filter):
    """Drop OTel's per-request 'Failed to detach context' error.

    Known cosmetic artifact of langfuse v4 (OTel-based) around sync generator streaming:
    the span context is reset from a different asyncio context when the SSE generator
    closes. Traces verified to export correctly regardless (Step 9 e2e). Filtered narrowly
    so anything else that logger raises still surfaces — this must not hide real errors.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        return "Failed to detach context" not in record.getMessage()


logging.getLogger("opentelemetry.context").addFilter(_DropDetachNoise())


def tracing_enabled(settings: Settings) -> bool:
    return bool(
        settings.langfuse_enabled and settings.langfuse_public_key and settings.langfuse_secret_key
    )


def get_langfuse(settings: Settings) -> Any:  # pragma: no cover - real I/O
    """Process-wide Langfuse client (created once; reused across warm invocations)."""
    global _client
    if _client is None:
        from langfuse import Langfuse

        _client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
            environment=settings.langfuse_environment,
        )
    return _client


def outcome_metadata(result: dict[str, Any]) -> dict[str, Any]:
    """Trace-level record of what happened. Pure — unit-tested."""
    retrieved = result.get("retrieved") or []
    return {
        "path": result.get("path"),
        "grounding_score": result.get("grounding_score"),
        "relevance_score": result.get("relevance_score"),
        "guardrail_action": result.get("guardrail_action"),
        "guardrail_reason": result.get("guardrail_reason"),
        "retrieved_chunk_ids": [getattr(c, "id", None) for c in retrieved],
    }


def traced_invoke(
    graph: Any,
    graph_input: dict[str, Any],
    config: dict[str, Any],
    *,
    settings: Settings,
    session_id: str,
    user_id: str,
) -> tuple[dict[str, Any], str]:  # pragma: no cover - real I/O wiring
    """Invoke the graph inside a Langfuse trace. Returns (result, correlation_id).

    When tracing is disabled/unconfigured, invokes the graph untraced but still returns a
    correlation_id so logs/audit are consistent whether or not Langfuse is on.
    """
    correlation_id = uuid.uuid4().hex
    if not tracing_enabled(settings):
        return graph.invoke(graph_input, config=config), correlation_id

    from langfuse import propagate_attributes
    from langfuse.langchain import CallbackHandler

    client = get_langfuse(settings)
    handler = CallbackHandler()
    cfg = {**config, "callbacks": [*config.get("callbacks", []), handler]}
    try:
        with client.start_as_current_observation(name="agent-run", as_type="span") as root:
            # Log the trace_id alongside the correlation_id so one request is traceable
            # across Langfuse, the structured logs, and the audit record (§7, §16).
            logger.info(
                "trace started",
                extra={"correlation_id": correlation_id, "trace_id": client.get_current_trace_id()},
            )
            with propagate_attributes(
                session_id=session_id,
                user_id=user_id,
                trace_name="apra-agent",
                metadata={"correlation_id": correlation_id},
            ):
                result = graph.invoke(graph_input, config=cfg)
            # Record the outcome so behaviour distribution is queryable (§7). v4 sets trace
            # tags only at creation (via propagate_attributes, before path is known), so the
            # path + guardrail scores + chunk ids go on trace metadata (equally filterable).
            root.update(metadata=outcome_metadata(result))
            root.set_trace_io(input={"query": graph_input}, output={"answer": result.get("answer")})
        return result, correlation_id
    finally:
        client.flush()


def traced_stream(
    graph: Any,
    graph_input: dict[str, Any],
    config: dict[str, Any],
    *,
    settings: Settings,
    session_id: str,
    user_id: str,
    correlation_id: str,
    stream_mode: Any = "messages",
) -> Iterator[Any]:  # pragma: no cover - real I/O wiring
    """Stream the graph inside a Langfuse trace, yielding raw ``graph.stream`` items.

    ``stream_mode`` is passed straight through (a list yields ``(mode, chunk)`` tuples). The
    trace metadata is set from the final checkpointed state after the stream drains, and
    ``flush()`` runs in a ``finally`` (the Lambda gotcha) — so it fires even if the client
    disconnects mid-stream.
    """
    if not tracing_enabled(settings):
        yield from graph.stream(graph_input, config=config, stream_mode=stream_mode)
        return

    from langfuse import propagate_attributes
    from langfuse.langchain import CallbackHandler

    client = get_langfuse(settings)
    handler = CallbackHandler()
    cfg = {**config, "callbacks": [*config.get("callbacks", []), handler]}
    try:
        with client.start_as_current_observation(name="agent-run", as_type="span") as root:
            logger.info(
                "trace started",
                extra={"correlation_id": correlation_id, "trace_id": client.get_current_trace_id()},
            )
            with propagate_attributes(
                session_id=session_id,
                user_id=user_id,
                trace_name="apra-agent",
                metadata={"correlation_id": correlation_id},
            ):
                yield from graph.stream(graph_input, config=cfg, stream_mode=stream_mode)
            root.update(metadata=outcome_metadata(graph.get_state(cfg).values))
    finally:
        client.flush()
