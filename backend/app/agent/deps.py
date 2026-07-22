"""Agent dependencies — the I/O collaborators the nodes need, injected so nodes stay
pure functions of state + deps and the graph is testable with fakes."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.agent import llm
from app.agent.tools.retrieval import search_regulations
from app.core.config import Settings
from app.ingestion import embed as embed_mod
from app.ingestion import pinecone_store as store
from app.models.retrieval import RetrievedChunk

# (draft, retrieved chunks) -> is the draft grounded in the passages?
GuardrailFn = Callable[[str, list[RetrievedChunk]], bool]


@dataclass
class AgentDeps:
    settings: Settings
    fast_llm: Any  # FAST chat model with search_regulations bound
    reasoning_llm: Any
    index: Any
    bedrock_embed_client: Any
    guardrail: GuardrailFn
    # Optional system-prompt override (None = load the versioned agent_system.md).
    agent_system_prompt: str | None = None


def stub_guardrail(draft: str, chunks: list[RetrievedChunk]) -> bool:  # noqa: ARG001
    """Step-5 placeholder — always passes. Replaced by the Bedrock guardrail at Step 7."""
    return True


def build_deps(settings: Settings) -> AgentDeps:  # pragma: no cover - real I/O wiring
    fast = llm.make_chat(
        settings.bedrock_model_id_fast,
        settings.bedrock_region,
        settings.generation_temperature,
        settings.generation_max_tokens,
    )
    reasoning = llm.make_chat(
        settings.bedrock_model_id_reasoning,
        settings.bedrock_region,
        settings.generation_temperature,
        settings.generation_max_tokens,
    )
    pc = store.get_pinecone(settings.pinecone_api_key)
    return AgentDeps(
        settings=settings,
        fast_llm=llm.bind_search_tool(fast, search_regulations),
        reasoning_llm=reasoning,
        index=pc.Index(settings.pinecone_index_name),
        bedrock_embed_client=embed_mod.make_bedrock_client(settings.bedrock_region),
        guardrail=stub_guardrail,
    )
