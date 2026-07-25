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

# Model tiering (§13): a cheap fast model for routing / tool decision / query-condensing,
# the stronger model only for grounded synthesis where answer quality shows. Haiku for the
# routing hop keeps the first-token latency low (perceived-latency work); Sonnet 5 drafts
# the answer. `au.` = the Australia (Sydney) inference profile — in-region latency + data
# residency for a regulatory demo. `us.`/`global.` also exist; `au.` keeps it in ap-southeast-2.
# NB: Sonnet 5's au. profile lists ACTIVE but is NOT entitled on this account (AccessDenied on
# invoke, smoke-tested 2026-07-23); Sonnet 4.6 is the newest accessible Sonnet in-region.
_FAST_MODEL = "au.anthropic.claude-haiku-4-5-20251001-v1:0"
_REASONING_MODEL = "au.anthropic.claude-sonnet-4-6"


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
    pinecone_index_name: str = "apraqa"  # the Step-4 index (2,430 vectors, ns v1)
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
    bedrock_model_id_fast: str = _FAST_MODEL  # routing / tool decision / query-condense (cheap)
    bedrock_model_id_reasoning: str = _REASONING_MODEL  # strict grounded synthesis (Sonnet 4.6)
    generation_temperature: float = 0.0  # deterministic answers
    # 2048 (was 1024): live answers hit the cap mid-sentence, and a truncated draft also
    # depresses the guardrail's grounding score. Cost: up to ~2x output tokens on long
    # answers (§13 flag) — bounded by the per-session quota and the global daily cap.
    generation_max_tokens: int = 2048
    # Below this top retrieval score, treat the corpus as silent and refuse. In-corpus
    # queries score ~0.6-0.76; out-of-corpus ~0.2-0.38 (observed at Step 4).
    retrieval_score_threshold: float = 0.45
    recursion_limit: int = 8  # hard cap — a runaway loop is the largest cost risk (§13)
    refusal_string: str = "I don't have the information to answer this."

    # --- Guardrail (Bedrock contextual grounding, §10) — the independent grounding check ---
    # Cost brake: off => the no-op stub, ZERO ApplyGuardrail calls. Never silently off — a
    # disabled guardrail logs a warning and drops grounding to prompt + retrieval threshold
    # only (see docs/ACCEPTED_RISKS.md). Default on.
    guardrail_enabled: bool = True  # master switch for ALL guardrails
    # Output-side contextual-grounding check. OFF by default (user decision 2026-07-24):
    # it false-positived on correct synthesised/formatted answers, and grounding is still
    # enforced by the strict prompt + retrieval-score threshold. Resource stays
    # provisioned (zero idle cost) so this is a one-flag re-enable. See ACCEPTED_RISKS.
    grounding_check_enabled: bool = False
    bedrock_guardrail_id: str = ""  # `scripts/tf.sh dev output guardrail_id`
    bedrock_guardrail_version: str = "1"  # published version; never DRAFT in prod
    bedrock_guardrail_region: str = ""  # where TF created it; defaults to aws_region
    # Input-side guardrail (question screening: denied topics / prompt attack / PII).
    # Split from the grounding guardrail 2026-07-24 — topics on the DRAFT false-positived
    # on obligation language. Empty => input screening skipped (local dev fallback).
    bedrock_input_guardrail_id: str = ""
    bedrock_input_guardrail_version: str = "1"

    # --- Eval-set generation (Step 15 tooling, dev-only) ---
    # Fable isn't on Bedrock, so the corpus-grounded eval generator uses the Anthropic API
    # directly. Key lives in .env (dev), never shipped to the Lambda. See app/eval/generate.py.
    anthropic_api_key: str = ""
    eval_generator_model: str = "claude-fable-5"

    # --- Langfuse tracing (§7) — one trace per request, one span per node ---
    langfuse_enabled: bool = True  # off => no tracing; the agent still runs
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    langfuse_environment: str = "local"  # local | dev | prod — groups traces per env

    # --- State / persistence (DynamoDB, §6) ---
    # Empty => in-memory checkpointer (local dev: threads live for the process). Set on
    # Lambda: containers come and go, so multiturn needs shared persistence.
    ddb_checkpointer_table: str = ""
    checkpoint_ttl_seconds: int = 86400  # conversations expire with the 24h session window

    # --- Secrets (§2.8 — Secrets Manager, never Lambda env vars) ---
    # Set on Lambda; empty locally (.env carries the keys). When set, get_settings()
    # overlays the secret's JSON fields (Pinecone / Langfuse / demo creds) onto these.
    secrets_manager_secret_id: str = ""

    # --- Auth (Cognito, §12) — one demo user, server-side exchange ---
    cognito_user_pool_id: str = ""  # empty => auth disabled (local dev / unit tests)
    cognito_client_id: str = ""
    cognito_demo_username: str = "demo"
    cognito_demo_password: str = ""  # from Secrets Manager; never the browser

    # --- Quotas + global cap (§12, §13) ---
    ddb_quota_table: str = ""  # empty => quota checks disabled (local dev)
    ddb_audit_table: str = ""  # empty => audit writes disabled (local dev)
    session_question_quota: int = 50
    session_ttl_seconds: int = 86400  # 24h
    audit_retention_days: int = 90  # §17: defined retention, enforced via TTL
    global_daily_spend_cap_usd: float = 5.0
    # Rough cost attribution for the cap counter (per 1K tokens, blended in/out, USD).
    # Deliberately conservative-high so the cap fires early rather than late.
    cost_per_1k_tokens_usd: float = 0.02

    @model_validator(mode="after")
    def _fill_empty_model_ids(self) -> "Settings":
        # .env may ship these keys empty; fall back to the default rather than "".
        if not self.bedrock_model_id_fast:
            self.bedrock_model_id_fast = _FAST_MODEL
        if not self.bedrock_model_id_reasoning:
            self.bedrock_model_id_reasoning = _REASONING_MODEL
        if not self.bedrock_guardrail_region:
            self.bedrock_guardrail_region = self.aws_region
        return self


def overlay_secrets(settings: Settings, secret_json: str) -> Settings:
    """Rebuild settings with fields from the Secrets Manager payload applied.

    Only keys that are real Settings fields are used (init kwargs beat env in pydantic
    settings), so the secret can carry exactly the sensitive values — pinecone_api_key,
    langfuse_public_key, langfuse_secret_key — and nothing else leaks in. Pure and
    unit-tested; the boto3 fetch lives in get_settings.
    """
    import json

    values = json.loads(secret_json)
    fields = {k.lower(): v for k, v in values.items() if k.lower() in Settings.model_fields}
    return Settings(**fields)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    # Deployed environments only: local dev reads keys from .env directly, and must not
    # require AWS reachability (or the secret existing) just to import the app.
    if settings.app_env != "local" and settings.secrets_manager_secret_id:  # pragma: no cover
        import boto3

        client = boto3.client("secretsmanager", region_name=settings.aws_region)
        payload = client.get_secret_value(SecretId=settings.secrets_manager_secret_id)
        settings = overlay_secrets(settings, payload["SecretString"])
    return settings
