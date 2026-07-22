#!/usr/bin/env bash
#
# Ask the local LangGraph agent a question (real Bedrock + Pinecone). Reads config from
# the repo-root .env.
#
#   scripts/agent.sh "What are the capital adequacy requirements for ADIs?"
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/../backend"

uv run python -m app.agent.cli "$@"
