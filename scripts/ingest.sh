#!/usr/bin/env bash
#
# Run the ingestion pipeline (or a retrieval check) locally against the corpus in
# dataset/standards/. Reads config from the repo-root .env (PINECONE_API_KEY, Bedrock).
#
#   scripts/ingest.sh ingest [--namespace v1] [--force] [--dry-run]
#   scripts/ingest.sh search "capital adequacy for ADIs" [--top-k 12]
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/../backend"

uv run python -m app.ingestion.cli "$@"
