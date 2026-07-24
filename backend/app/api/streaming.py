"""Server-Sent Events for the chat endpoint — real token streaming from the agent.

Grounding note (§6 + §10): tokens from the answer nodes stream as they are produced; the
guardrail runs *after* generation, so the terminal `done` event carries the authoritative
outcome. If the guardrail blocks, `done` reports `path=guardrail_blocked` with the refusal,
and the client replaces the streamed draft. This is the §6 streaming behaviour with the
guardrail as the post-check.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from langchain_core.messages import HumanMessage

from app.core import tracing
from app.core.config import Settings
from app.models.api import ChatDone, CitationOut

# Nodes whose LLM tokens are user-facing: `generate` (regulatory answer) and `agent` (the
# general reply — on a regulatory turn the agent emits a tool call with empty text, which the
# non-empty-text filter naturally drops, so routing tokens never leak).
_ANSWER_NODES = {"generate", "agent"}

# Progress shown while the (inherently multi-step) pipeline runs before the first answer
# token — so a regulatory turn never shows a blank screen during retrieval + prefill. Only
# stages that finish BEFORE generation are useful here (generate/guardrail run after the
# tokens already stream).
_STATUS = {
    "retrieve": "Searching the standards…",
    "reorder": "Drafting a grounded answer…",
}


def _status_payload(node: str, update: dict[str, Any]) -> dict[str, Any]:
    label = _STATUS[node]
    if node == "retrieve":
        n = len(update.get("retrieved") or [])
        if n:
            label = f"Found {n} relevant passages…"
    return {"stage": node, "status": label}


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _chunk_text(message: Any) -> str:
    """Text out of an AIMessageChunk whose content may be a str or a list of blocks."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    return str(content)


def _done_payload(
    final_state: dict[str, Any], correlation_id: str, quota_remaining: int | None
) -> dict[str, Any]:
    citations = [
        CitationOut(
            label=c.label(),
            standard_id=c.standard_id,
            title=c.title,
            doc_id=c.doc_id,
            chunk_indexes=c.chunk_indexes,
        )
        for c in (final_state.get("citations") or [])
    ]
    return ChatDone(
        path=final_state.get("path"),
        answer=final_state.get("answer", ""),
        citations=citations,
        correlation_id=correlation_id,
        quota_remaining=quota_remaining,
    ).model_dump()


def chat_events(
    graph: Any,
    message: str,
    *,
    settings: Settings,
    thread_id: str,
    session_id: str,
    user_id: str,
    correlation_id: str,
    quota_remaining: int | None = None,
    on_complete: Any = None,  # Callable[[dict], None]: spend + audit hooks (§13, §17)
) -> Iterator[str]:
    """Yield SSE frames: `token` events as the answer streams, then a terminal `done`."""
    graph_input = {"messages": [HumanMessage(content=message)]}
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": settings.recursion_limit,
    }
    # Immediate feedback at t~0 — the agent's routing hop takes a couple of seconds before
    # the first pipeline status, so without this the screen is blank until then.
    yield _sse("status", {"stage": "start", "status": "Thinking…"})
    seen_status: set[str] = set()
    for mode, chunk in tracing.traced_stream(
        graph,
        graph_input,
        config,
        settings=settings,
        session_id=session_id,
        user_id=user_id,
        correlation_id=correlation_id,
        stream_mode=["updates", "messages"],
    ):
        if mode == "messages":
            message_chunk, metadata = chunk
            if metadata.get("langgraph_node") not in _ANSWER_NODES:
                continue
            text = _chunk_text(message_chunk)
            if text:
                yield _sse("token", {"text": text})
        elif mode == "updates":
            # A node just finished — surface progress so the UI is alive during the
            # retrieval + prefill wait, before the first answer token.
            for node, update in chunk.items():
                if node in _STATUS and node not in seen_status:
                    seen_status.add(node)
                    yield _sse("status", _status_payload(node, update))

    final_state = graph.get_state(config).values
    if on_complete is not None:
        on_complete(final_state)
    yield _sse("done", _done_payload(final_state, correlation_id, quota_remaining))
