"""Small shared helpers for reading LangChain message content."""

from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage


def message_text(msg: AnyMessage) -> str:
    """Extract plain text from a message whose content may be a string or block list."""
    content: Any = msg.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict))
    return str(content)


def last_human_text(messages: Sequence[AnyMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return message_text(msg)
    return ""


def tool_query(messages: Sequence[AnyMessage], fallback: str) -> str:
    """The query the model passed to search_regulations, or the raw human text."""
    for msg in reversed(messages):
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            args = tool_calls[0].get("args", {})
            return str(args.get("query") or fallback)
    return fallback


def last_tool_call_id(messages: Sequence[AnyMessage]) -> str | None:
    """Id of the most recent search_regulations tool call, to answer it with a ToolMessage.

    None when no tool call is pending (e.g. unit tests exercising a node in isolation).
    """
    for msg in reversed(messages):
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            call_id = tool_calls[0].get("id")
            return str(call_id) if call_id is not None else None
    return None
