"""Agent dependencies — the I/O collaborators the nodes need, injected so nodes stay
pure functions of state + deps and the graph is testable with fakes."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import boto3

from app.agent import llm
from app.agent.tools.retrieval import search_regulations
from app.core.config import Settings
from app.core.guardrail import GuardrailVerdict, apply_guardrail
from app.ingestion import embed as embed_mod
from app.ingestion import pinecone_store as store

logger = logging.getLogger(__name__)

# (draft, context passages, query) -> verdict. Independent of the model (CLAUDE.md §10).
GuardrailFn = Callable[[str, str, str], GuardrailVerdict]
# (query) -> verdict. Input-side screening: denied topics / prompt attack / PII (§10).
InputGuardrailFn = Callable[[str], GuardrailVerdict]


@dataclass
class AgentDeps:
    settings: Settings
    fast_llm: Any  # FAST chat model with search_regulations bound
    reasoning_llm: Any
    index: Any
    bedrock_embed_client: Any
    guardrail: GuardrailFn
    # Input-side screening (None = skipped; deployed envs wire the input guardrail).
    input_guardrail: InputGuardrailFn | None = None
    # Optional system-prompt override (None = load the versioned agent_system.md).
    agent_system_prompt: str | None = None


def stub_guardrail(draft: str, context: str, query: str) -> GuardrailVerdict:  # noqa: ARG001
    """No-op fallback (Step-5 default, and when the guardrail is disabled/unconfigured).

    Returns grounded=True so the pipeline proceeds — grounding then rests on the strict
    prompt + retrieval threshold alone, NOT the independent check. Marked DISABLED so a
    trace/audit record shows the guardrail did not run.
    """
    return GuardrailVerdict(grounded=True, action="DISABLED")


def _make_guardrail(settings: Settings) -> GuardrailFn:  # pragma: no cover - real I/O wiring
    """The output-side contextual-grounding check when enabled + configured; otherwise the
    no-op stub (never silent). Input-side screening (PII/topics/attack) is separate."""
    if not settings.guardrail_enabled or not settings.grounding_check_enabled:
        logger.warning(
            "Contextual-grounding check OFF (grounding_check_enabled=%s, guardrail_enabled=%s) "
            "— grounding rests on the strict prompt + retrieval-score threshold, not the "
            "independent check. Deliberate; see docs/ACCEPTED_RISKS.md. Input-side screening "
            "(PII / prompt-attack / denied topics) is unaffected.",
            settings.grounding_check_enabled,
            settings.guardrail_enabled,
        )
        return stub_guardrail
    if not settings.bedrock_guardrail_id:
        logger.warning(
            "Guardrail enabled but BEDROCK_GUARDRAIL_ID is unset — using the no-op stub. "
            "Set it from `scripts/tf.sh dev output guardrail_id`."
        )
        return stub_guardrail

    client = boto3.client("bedrock-runtime", region_name=settings.bedrock_guardrail_region)
    gid = settings.bedrock_guardrail_id
    ver = settings.bedrock_guardrail_version

    def _run(draft: str, context: str, query: str) -> GuardrailVerdict:
        return apply_guardrail(client, gid, ver, draft=draft, passages=context, query=query)

    return _run


def _make_input_guardrail(settings: Settings) -> InputGuardrailFn | None:  # pragma: no cover
    """Question screening when enabled + configured; None (skipped) otherwise."""
    from app.core.guardrail import apply_input_guardrail

    if not settings.guardrail_enabled or not settings.bedrock_input_guardrail_id:
        if settings.guardrail_enabled:
            logger.warning(
                "BEDROCK_INPUT_GUARDRAIL_ID unset — question-side screening (denied "
                "topics / prompt attack / PII) is OFF. Set it from "
                "`scripts/tf.sh dev output input_guardrail_id`."
            )
        return None

    client = boto3.client("bedrock-runtime", region_name=settings.bedrock_guardrail_region)
    gid = settings.bedrock_input_guardrail_id
    ver = settings.bedrock_input_guardrail_version

    def _run(query: str) -> GuardrailVerdict:
        return apply_input_guardrail(client, gid, ver, query=query)

    return _run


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
        guardrail=_make_guardrail(settings),
        input_guardrail=_make_input_guardrail(settings),
    )
