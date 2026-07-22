"""generate node — draft the grounded answer from retrieved context ONLY (strict prompt).

The prompt instructs the model to answer solely from context and to emit the exact
refusal string when the context does not contain the answer.
"""

from typing import Any

from langchain_core.messages import HumanMessage

from app.agent import prompts
from app.agent.nodes._helpers import message_text
from app.agent.state import AgentState


def generate_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    prompt = prompts.load("generate_strict").format(
        context=state.get("context", ""),
        question=state.get("query", ""),
    )
    ai = deps.reasoning_llm.invoke([HumanMessage(content=prompt)])
    return {"draft": message_text(ai).strip()}
