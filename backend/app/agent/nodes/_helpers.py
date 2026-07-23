"""Small shared helpers for reading LangChain message content."""

from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage, ToolMessage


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


def _answered_ids(messages: Sequence[AnyMessage]) -> set[str]:
    return {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}


def pending_tool_call_ids(messages: Sequence[AnyMessage]) -> list[str]:
    """Unanswered tool-call ids on the most recent tool-calling AI message.

    The model may emit several search_regulations calls in one turn; EVERY tool_use id
    must receive a ToolMessage or Bedrock rejects the whole history on the next turn
    (\"Expected toolResult blocks ... for the following Ids\"). Empty when nothing is
    pending (e.g. unit tests exercising a node in isolation).
    """
    answered = _answered_ids(messages)
    for msg in reversed(messages):
        tool_calls = getattr(msg, "tool_calls", None)
        if tool_calls:
            ids = (call.get("id") for call in tool_calls)
            return [str(i) for i in ids if i is not None and i not in answered]
    return []


def repaired_history(messages: Sequence[AnyMessage]) -> list[AnyMessage]:
    """A view of the history with synthetic results inserted for dangling tool calls.

    A crash (or an old bug) between a tool call and its ToolMessage poisons the persisted
    thread — Bedrock rejects every later turn. Healing the LLM's *view* (never the
    checkpoint) makes such threads recover instead of failing forever. Synthetic results
    sit directly after their AI message, where the Converse API requires them.
    """
    answered = _answered_ids(messages)
    out: list[AnyMessage] = []
    for msg in messages:
        out.append(msg)
        for call in getattr(msg, "tool_calls", None) or []:
            call_id = call.get("id")
            if call_id is not None and call_id not in answered:
                out.append(
                    ToolMessage(content="(no result recorded)", tool_call_id=str(call_id))
                )
    return out
