#!/usr/bin/env bash
#
# Run the eval suite: the agent over the corpus-grounded eval set, scored by the LLM judge
# (real Bedrock + Pinecone). Reads config from the repo-root .env.
#
#   scripts/eval.sh                       # full benchmark (dataset/test.csv, ~300)
#   scripts/eval.sh --gate                # deploy-gate subset (dataset/test_gate.csv, ~50)
#   scripts/eval.sh --limit 10            # quick subset
#   scripts/eval.sh --slice refuse        # safety slice only
#   scripts/eval.sh --slice refuse --weaken   # negative test (refusal must drop)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/../backend"

uv run python -m app.eval.cli "$@"
