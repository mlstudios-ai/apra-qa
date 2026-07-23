"""agent node — the conversational LLM (cheap FAST model) that decides the turn.

Replies directly to general turns; for a regulatory turn it emits a `search_regulations`
tool call rather than answering from its own knowledge (CLAUDE.md §6).
"""

from typing import Any

from langchain_core.messages import SystemMessage

from app.agent import prompts
from app.agent.nodes._helpers import last_human_text, repaired_history
from app.agent.state import AgentState, turn_reset


def agent_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    # deps may override the system prompt (used by the eval's --weaken negative test).
    system_text = getattr(deps, "agent_system_prompt", None) or prompts.load("agent_system")
    system = SystemMessage(content=system_text)
    # repaired_history: a thread poisoned by a dangling tool_use (crash mid-pipeline)
    # recovers instead of failing on every later turn. LLM view only, never persisted.
    ai = deps.fast_llm.invoke([system, *repaired_history(state["messages"])])
    # Entry point runs once per turn: reset per-turn working state so nothing (citations,
    # guardrail verdict, retrieved chunks) leaks from the previous turn into this one.
    return {**turn_reset(), "messages": [ai], "query": last_human_text(state["messages"])}
