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


def _done_payload(final_state: dict[str, Any], correlation_id: str) -> dict[str, Any]:
    citations = [
        CitationOut(label=c.label(), standard_id=c.standard_id, title=c.title)
        for c in (final_state.get("citations") or [])
    ]
    return ChatDone(
        path=final_state.get("path"),
        answer=final_state.get("answer", ""),
        citations=citations,
        correlation_id=correlation_id,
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
) -> Iterator[str]:
    """Yield SSE frames: `token` events as the answer streams, then a terminal `done`."""
    graph_input = {"messages": [HumanMessage(content=message)]}
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": settings.recursion_limit,
    }
    for message_chunk, metadata in tracing.traced_stream(
        graph,
        graph_input,
        config,
        settings=settings,
        session_id=session_id,
        user_id=user_id,
        correlation_id=correlation_id,
    ):
        if metadata.get("langgraph_node") not in _ANSWER_NODES:
            continue
        text = _chunk_text(message_chunk)
        if text:
            yield _sse("token", {"text": text})

    final_state = graph.get_state(config).values
    yield _sse("done", _done_payload(final_state, correlation_id))
