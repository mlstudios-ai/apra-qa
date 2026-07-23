#!/usr/bin/env bash
#
# Run the FastAPI app locally under uvicorn (real Bedrock + Pinecone; reads repo-root .env).
# Confirms streaming before any deploy:
#
#   scripts/serve.sh
#   curl -N -X POST localhost:8080/api/chat -H 'content-type: application/json' \
#     -d '{"message":"What are the capital adequacy requirements for ADIs?"}'
#   curl localhost:8080/api/health
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/../backend"

exec uv run uvicorn app.api.main:app --host 0.0.0.0 --port "${PORT:-8080}" "$@"
