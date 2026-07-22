#!/usr/bin/env bash
#
# Run the eval suite: the agent over dataset/test.csv, scored by the LLM judge (real
# Bedrock + Pinecone). Reads config from the repo-root .env.
#
#   scripts/eval.sh                       # full set + baseline
#   scripts/eval.sh --limit 10            # quick subset
#   scripts/eval.sh --slice refuse        # safety slice only
#   scripts/eval.sh --slice refuse --weaken   # negative test (refusal must drop)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/../backend"

uv run python -m app.eval.cli "$@"
