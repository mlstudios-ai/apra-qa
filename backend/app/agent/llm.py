"""Bedrock chat model factory (Converse API — supports tool calling).

Model tiering (§13): a cheap fast model for the routing/tool-decision hop, the reasoning
model for grounded synthesis. Both default to Haiku 4.5 (see docs/model choice).
"""

from typing import Any

from langchain_aws import ChatBedrockConverse


def make_chat(
    model_id: str,
    region: str,
    temperature: float,
    max_tokens: int,
) -> ChatBedrockConverse:
    return ChatBedrockConverse(
        model=model_id,
        region_name=region,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def bind_search_tool(llm: ChatBedrockConverse, tool: Any) -> Any:  # noqa: ANN401
    """Bind the search_regulations tool so the model can decide to call it."""
    return llm.bind_tools([tool])
