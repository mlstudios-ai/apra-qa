#!/usr/bin/env bash
#
# Terraform wrapper for an env directory that derives the S3 backend config at run time,
# so the account ID / state-bucket name is NEVER committed (no backend.hcl needed). Runs
# identically locally and in CI. The account ID comes from the caller's own identity.
#
# Usage:
#   scripts/tf.sh <env> <terraform args...>
#   scripts/tf.sh dev validate
#   scripts/tf.sh dev plan -lock=false -no-color
#
# Override prefix/region via env vars (must match Terraform's vars):
#   NAME_PREFIX=apraqa AWS_REGION=ap-southeast-2 scripts/tf.sh dev plan
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

ENV="${1:?usage: scripts/tf.sh <env|global> <terraform args...>}"; shift
NAME_PREFIX="${NAME_PREFIX:-apraqa}"
AWS_REGION="${AWS_REGION:-ap-southeast-2}"

# `global` is the account-scoped root (ECR / deploy roles / budget); every other value
# is an environment under envs/. Both use the same S3 backend, keyed by <name>.
if [ "$ENV" = "global" ]; then
  DIR="terraform/global"
else
  DIR="terraform/envs/${ENV}"
fi

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"

terraform -chdir="$DIR" init -input=false -reconfigure \
  -backend-config="bucket=${NAME_PREFIX}-tfstate-${ACCOUNT_ID}" \
  -backend-config="key=${ENV}/terraform.tfstate" \
  -backend-config="region=${AWS_REGION}" \
  -backend-config="dynamodb_table=${NAME_PREFIX}-tflock" \
  -backend-config="encrypt=true" >/dev/null

terraform -chdir="$DIR" "$@"
