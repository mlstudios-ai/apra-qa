"""LangGraph assembly (CLAUDE.md §6).

agent ─┬─ general ───────────────────────────► converse ─► END
       └─ regulatory ─► retrieve ─► reorder ─► generate ─► guardrail ─► cite ─► END
                           │                       │
                           │ no context            │ ungrounded / blocked
                           └──────────► refuse ◄────┘
"""

from functools import partial
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from app.agent.checkpointer import state_serializer
from app.agent.deps import AgentDeps
from app.agent.nodes.agent import agent_node
from app.agent.nodes.cite import cite_node
from app.agent.nodes.converse import converse_node
from app.agent.nodes.generate import generate_node
from app.agent.nodes.guardrail import guardrail_node
from app.agent.nodes.refuse import refuse_node
from app.agent.nodes.reorder import reorder_node
from app.agent.nodes.retrieve import retrieve_node
from app.agent.routing import (
    route_after_agent,
    route_after_generate,
    route_after_guardrail,
    route_after_retrieve,
)
from app.agent.state import AgentState


def build_graph(deps: AgentDeps, checkpointer: Any = None) -> Any:  # noqa: ANN401
    g = StateGraph(AgentState)

    g.add_node("agent", partial(agent_node, deps=deps))
    g.add_node("converse", partial(converse_node, deps=deps))
    g.add_node("retrieve", partial(retrieve_node, deps=deps))
    g.add_node("reorder", partial(reorder_node, deps=deps))
    g.add_node("generate", partial(generate_node, deps=deps))
    g.add_node("guardrail", partial(guardrail_node, deps=deps))
    g.add_node("cite", partial(cite_node, deps=deps))
    g.add_node("refuse", partial(refuse_node, deps=deps))

    g.set_entry_point("agent")
    g.add_conditional_edges(
        "agent", route_after_agent, {"retrieve": "retrieve", "converse": "converse"}
    )
    g.add_edge("converse", END)
    g.add_conditional_edges(
        "retrieve",
        partial(route_after_retrieve, threshold=deps.settings.retrieval_score_threshold),
        {"reorder": "reorder", "refuse": "refuse"},
    )
    g.add_edge("reorder", "generate")
    g.add_conditional_edges(
        "generate",
        partial(route_after_generate, refusal_string=deps.settings.refusal_string),
        {"guardrail": "guardrail", "refuse": "refuse"},
    )
    g.add_conditional_edges(
        "guardrail", route_after_guardrail, {"cite": "cite", "refuse": "refuse"}
    )
    g.add_edge("cite", END)
    g.add_edge("refuse", END)

    # state_serializer registers our Pydantic state types with the in-memory saver too,
    # so local dev matches the DynamoDB saver and the "unregistered type" warning is gone.
    return g.compile(checkpointer=checkpointer or MemorySaver(serde=state_serializer()))
