"""retrieve node — embed the query and similarity-search the corpus (reuses Step 4).

If retrieval finds no relevant context, routing sends the request to `refuse` (a
first-class safety path, not an error).
"""

from typing import Any

from app.agent.nodes._helpers import tool_query
from app.agent.state import AgentState
from app.agent.tools.retrieval import retrieve_chunks


def retrieve_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401
    query = tool_query(state["messages"], state.get("query", ""))

    # Input-side guardrail (§10): screen the QUESTION for advice-seeking / prompt attacks
    # / PII before any retrieval or generation spend. An intervention routes to refuse
    # (empty retrieval fails the score threshold) tagged as a guardrail block.
    input_screen = getattr(deps, "input_guardrail", None)
    if input_screen is not None:
        verdict = input_screen(query)
        if verdict.action == "GUARDRAIL_INTERVENED":
            return {
                "retrieved": [],
                "query": query,
                "grounded": False,
                "guardrail_action": verdict.action,
                "guardrail_reason": f"input:{verdict.reason}",
            }

    chunks = retrieve_chunks(
        index=deps.index,
        bedrock_client=deps.bedrock_embed_client,
        model_id=deps.settings.bedrock_embed_model_id,
        namespace=deps.settings.pinecone_namespace,
        query=query,
        top_k=deps.settings.retrieval_top_k,
    )
    return {"retrieved": chunks, "query": query}
