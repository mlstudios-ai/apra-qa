"""Typed application settings (CLAUDE.md §18 — no magic numbers, no scattered os.environ).

Loaded from the repo-root .env in local dev; real env vars always take precedence, so a
deployed Lambda supplies values from Secrets Manager / Terraform-set env without a file.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three parents up from the package dir.
_REPO_ROOT = Path(__file__).resolve().parents[3]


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

    # --- Bedrock embeddings ---
    bedrock_region: str = "us-east-1"
    bedrock_embed_model_id: str = "cohere.embed-english-v3"
    embed_dimension: int = 1024  # cohere.embed-english-v3

    # --- Pinecone ---
    pinecone_api_key: str = ""
    pinecone_index_name: str = "apraqa-standards"
    pinecone_namespace: str = "v1"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"

    # --- Ingestion / retrieval ---
    corpus_dir: Path = _REPO_ROOT / "dataset" / "standards"
    chunk_size: int = 2048  # large chunks: regulatory provisions lose meaning fragmented
    chunk_overlap: int = 400
    retrieval_top_k: int = 12
    embed_batch_size: int = 90  # cohere Bedrock caps texts per request
    upsert_batch_size: int = 100


@lru_cache
def get_settings() -> Settings:
    return Settings()
