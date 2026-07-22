#!/usr/bin/env bash
#
# One-time IAM bootstrap — RUN AS ADMIN, with credentials for the DEV account.
#
# Creates the `<prefix>-deployer` provisioning role (PowerUserAccess + a scoped
# IAM-management policy) that the dev user assumes to run Terraform, and grants the dev
# user `sts:AssumeRole` on it. This is a deliberate bootstrap exception — like the
# state-backend bootstrap — because you can't Terraform your way into the very
# permissions Terraform needs. Idempotent.
#
# Usage (as admin, in the DEV account):
#   AWS_PROFILE=<your-admin-profile> scripts/bootstrap-deployer-role.sh
#   # optionally override the prefix (default: apraqa) and/or dev user (default: aiengineer):
#   NAME_PREFIX=apraqa DEV_USER=aiengineer AWS_PROFILE=<admin> scripts/bootstrap-deployer-role.sh
#
# NAME_PREFIX must match Terraform's var.name_prefix so role/resource names line up.
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

NAME_PREFIX="${NAME_PREFIX:-apraqa}"
DEV_USER="${DEV_USER:-aiengineer}"
ROLE_NAME="${NAME_PREFIX}-deployer"
POLICY_DIR="scripts/iam"

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
CALLER="$(aws sts get-caller-identity --query Arn --output text)"
echo ">> Account: $ACCOUNT_ID   Caller: $CALLER"
echo ">> This must be the DEV account, and you must be an admin here."
read -r -p ">> Create/refresh '$ROLE_NAME' (assumable by user '$DEV_USER')? [y/N] " ok
[[ "$ok" == "y" || "$ok" == "Y" ]] || { echo "aborted"; exit 1; }

render() {
  sed -e "s|\${ACCOUNT_ID}|$ACCOUNT_ID|g" \
      -e "s|\${DEV_USER}|$DEV_USER|g" \
      -e "s|\${NAME_PREFIX}|$NAME_PREFIX|g" "$1"
}

# 1. Create or refresh the deployer role + trust policy.
if aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  aws iam update-assume-role-policy --role-name "$ROLE_NAME" \
    --policy-document "$(render "$POLICY_DIR/deployer-trust-policy.json")"
  echo ">> refreshed trust policy on existing $ROLE_NAME"
else
  aws iam create-role --role-name "$ROLE_NAME" \
    --description "Provisioning/deployment role for apra-qa, IaC-tool agnostic (assumed by $DEV_USER)" \
    --assume-role-policy-document "$(render "$POLICY_DIR/deployer-trust-policy.json")" \
    --max-session-duration 3600 >/dev/null
  echo ">> created $ROLE_NAME"
fi

# 2. PowerUserAccess (everything except iam:/organizations:/account:) + scoped IAM mgmt.
aws iam attach-role-policy --role-name "$ROLE_NAME" \
  --policy-arn arn:aws:iam::aws:policy/PowerUserAccess
aws iam put-role-policy --role-name "$ROLE_NAME" \
  --policy-name "${NAME_PREFIX}-iam-management" \
  --policy-document "$(render "$POLICY_DIR/deployer-iam-management-policy.json")"
echo ">> attached PowerUserAccess + inline apraqa-iam-management"

# 3. Let the dev user assume it (its only elevated standing privilege).
aws iam put-user-policy --user-name "$DEV_USER" \
  --policy-name "assume-${NAME_PREFIX}-deployer" \
  --policy-document "$(render "$POLICY_DIR/aiengineer-assume-deployer-policy.json")"
echo ">> granted $DEV_USER sts:AssumeRole on $ROLE_NAME"

echo
echo "=========================================================================="
echo " DONE. Add this line to terraform/envs/dev/terraform.tfvars (gitignored):"
echo
echo "   deployer_role_arn = \"arn:aws:iam::$ACCOUNT_ID:role/$ROLE_NAME\""
echo
echo " Then Terraform will assume the role automatically. If budget apply still"
echo " denies, enable 'IAM user and role access to Billing' in Account settings."
echo "=========================================================================="
