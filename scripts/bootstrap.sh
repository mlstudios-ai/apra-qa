#!/usr/bin/env bash
#
# One-time Terraform remote-state bootstrap (PLAN.md Step 1).
#
# Creates the versioned S3 state bucket + DynamoDB lock table using LOCAL state (the
# only place local state is used), then generates the per-account backend.hcl for each
# environment. Idempotent — a second run is a no-op. Fork-portable: the AWS account ID
# is derived at run time, never hardcoded.
#
# Usage:
#   scripts/bootstrap.sh          # init + plan (review only, no changes)
#   scripts/bootstrap.sh apply    # init + apply, then write backend.hcl for dev/prod
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

BOOTSTRAP_DIR="terraform/bootstrap"
ACTION="${1:-plan}"

echo ">> terraform init ($BOOTSTRAP_DIR)"
terraform -chdir="$BOOTSTRAP_DIR" init -input=false

case "$ACTION" in
  plan)
    terraform -chdir="$BOOTSTRAP_DIR" plan -input=false
    echo ">> Review the plan above. To create the backend, run: scripts/bootstrap.sh apply"
    ;;
  apply)
    terraform -chdir="$BOOTSTRAP_DIR" apply -input=false -auto-approve
    bucket="$(terraform -chdir="$BOOTSTRAP_DIR" output -raw state_bucket_name)"
    table="$(terraform -chdir="$BOOTSTRAP_DIR" output -raw lock_table_name)"
    region="$(terraform -chdir="$BOOTSTRAP_DIR" output -raw region)"
    for env in dev prod; do
      cat > "terraform/envs/${env}/backend.hcl" <<HCL
bucket         = "${bucket}"
key            = "${env}/terraform.tfstate"
region         = "${region}"
dynamodb_table = "${table}"
encrypt        = true
HCL
      echo ">> wrote terraform/envs/${env}/backend.hcl"
    done
    echo ">> Next: (cd terraform/envs/dev && terraform init -backend-config=backend.hcl)"
    ;;
  *)
    echo "usage: scripts/bootstrap.sh [plan|apply]" >&2
    exit 1
    ;;
esac
