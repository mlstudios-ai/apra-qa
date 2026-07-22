"""Typed application settings (CLAUDE.md §18 — no magic numbers, no scattered os.environ).

Loaded from the repo-root .env in local dev; real env vars always take precedence, so a
deployed Lambda supplies values from Secrets Manager / Terraform-set env without a file.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three parents up from the package dir.
_REPO_ROOT = Path(__file__).resolve().parents[3]

# Cheapest coherent setup (see docs): Haiku 4.5 for both routing and synthesis. Bump the
# reasoning model to Sonnet 5 only if the eval gate (Step 6) shows synthesis is too weak.
# `au.` = the Australia (Sydney) inference profile — in-region latency + data residency for
# a regulatory demo. `us.`/`global.` also exist; `au.` keeps everything in ap-southeast-2.
_DEFAULT_MODEL = "au.anthropic.claude-haiku-4-5-20251001-v1:0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env carries many keys for later steps; ignore unknown here
        case_sensitive=False,
    )

    # --- Runtime ---
    app_env: str = "local"
    aws_region: str = "ap-southeast-2"

    # --- Bedrock (models + embeddings) ---
    # ap-southeast-2 (Sydney): same region as the app + guardrail, so LLM/embed calls stay
    # in-region (latency) and in-country (data residency). Cohere embed-english-v3 is
    # available here and identical to what the index was built with — no re-embed needed.
    bedrock_region: str = "ap-southeast-2"
    bedrock_embed_model_id: str = "cohere.embed-english-v3"
    embed_dimension: int = 1024  # cohere.embed-english-v3

    # --- Pinecone ---
    pinecone_api_key: str = ""
    pinecone_index_name: str = "apraqa-standards"
    pinecone_namespace: str = "v1"
    pinecone_cloud: str = "aws"
    # NOT ap-southeast-2 on purpose: Pinecone serverless offers only us-east-1 / us-west-2 /
    # eu-west-1 on AWS — no Sydney region exists. The single query costs ~0.44s (measured)
    # and the corpus is public APRA standards (no residency concern; user questions +
    # answers stay in-country via Bedrock ap-southeast-2). us-west-2 would trim ~0.1s but
    # needs a re-ingest — not worth it. See docs/ARCHITECTURE.md + ACCEPTED_RISKS.md.
    pinecone_region: str = "us-east-1"

    # --- Ingestion / retrieval ---
    corpus_dir: Path = _REPO_ROOT / "dataset" / "standards"
    chunk_size: int = 2048  # large chunks: regulatory provisions lose meaning fragmented
    chunk_overlap: int = 400
    retrieval_top_k: int = 12
    embed_batch_size: int = 90  # cohere Bedrock caps texts per request
    upsert_batch_size: int = 100

    # --- Agent / generation (Bedrock Claude) ---
    # Newer Claude on Bedrock invokes via a cross-region inference profile (us.anthropic.*).
    bedrock_model_id_fast: str = _DEFAULT_MODEL  # routing / tool decision (cheap)
    bedrock_model_id_reasoning: str = _DEFAULT_MODEL  # strict grounded synthesis
    generation_temperature: float = 0.0  # deterministic answers
    generation_max_tokens: int = 1024
    # Below this top retrieval score, treat the corpus as silent and refuse. In-corpus
    # queries score ~0.6-0.76; out-of-corpus ~0.2-0.38 (observed at Step 4).
    retrieval_score_threshold: float = 0.45
    recursion_limit: int = 8  # hard cap — a runaway loop is the largest cost risk (§13)
    refusal_string: str = "I don't have the information to answer this."

    # --- Guardrail (Bedrock contextual grounding, §10) — the independent grounding check ---
    # Cost brake: off => the no-op stub, ZERO ApplyGuardrail calls. Never silently off — a
    # disabled guardrail logs a warning and drops grounding to prompt + retrieval threshold
    # only (see docs/ACCEPTED_RISKS.md). Default on.
    guardrail_enabled: bool = True
    bedrock_guardrail_id: str = ""  # `scripts/tf.sh dev output guardrail_id`
    bedrock_guardrail_version: str = "1"  # published version; never DRAFT in prod
    bedrock_guardrail_region: str = ""  # where TF created it; defaults to aws_region

    # --- Langfuse tracing (§7) — one trace per request, one span per node ---
    langfuse_enabled: bool = True  # off => no tracing; the agent still runs
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_environment: str = "local"  # local | dev | prod — groups traces per env

    @model_validator(mode="after")
    def _fill_empty_model_ids(self) -> "Settings":
        # .env may ship these keys empty; fall back to the default rather than "".
        if not self.bedrock_model_id_fast:
            self.bedrock_model_id_fast = _DEFAULT_MODEL
        if not self.bedrock_model_id_reasoning:
            self.bedrock_model_id_reasoning = _DEFAULT_MODEL
        if not self.bedrock_guardrail_region:
            self.bedrock_guardrail_region = self.aws_region
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
