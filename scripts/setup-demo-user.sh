#!/usr/bin/env bash
#
# Provision the demo user's password (§12): generate → set permanent in Cognito → merge
# into the app secret. The password lives in Cognito + Secrets Manager ONLY — never
# Terraform state, never the repo, never printed. Safe to re-run (rotates the password).
#
# Usage: scripts/setup-demo-user.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
AWS_REGION="${AWS_REGION:-ap-southeast-2}"
TF_ENV="${TF_ENV:-dev}"  # TF_ENV=prod for the production stack

POOL_ID="$("$SCRIPT_DIR/tf.sh" "$TF_ENV" output -raw cognito_user_pool_id)"
SECRET_ID="$("$SCRIPT_DIR/tf.sh" "$TF_ENV" output -raw app_secret_id)"

# Provisioning action — assume the deployer role (the human identity deliberately lacks
# Cognito admin powers; see scripts/iam/). Same pattern as the Terraform provider.
ROLE_ARN="${DEPLOYER_ROLE_ARN:-$(sed -n 's/^deployer_role_arn *= *"\(.*\)"/\1/p' "$REPO_ROOT/terraform/envs/dev/terraform.tfvars" 2>/dev/null || true)}"
if [ -n "$ROLE_ARN" ]; then
  CREDS_JSON="$(aws sts assume-role --role-arn "$ROLE_ARN" \
    --role-session-name setup-demo-user --query Credentials --output json)"
  AWS_ACCESS_KEY_ID="$(printf '%s' "$CREDS_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["AccessKeyId"])')"
  AWS_SECRET_ACCESS_KEY="$(printf '%s' "$CREDS_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["SecretAccessKey"])')"
  AWS_SESSION_TOKEN="$(printf '%s' "$CREDS_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["SessionToken"])')"
  export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN
fi

# 24 url-safe random chars ≈ 143 bits — satisfies the pool policy by construction.
PASSWORD="$(python3 -c 'import secrets,string; a=string.ascii_letters+string.digits; print("".join(secrets.choice(a) for _ in range(24)))')"

aws cognito-idp admin-set-user-password --region "$AWS_REGION" \
  --user-pool-id "$POOL_ID" --username demo \
  --password "$PASSWORD" --permanent

# Merge into the existing secret (preserving Pinecone/Langfuse keys).
CURRENT="$(aws secretsmanager get-secret-value --region "$AWS_REGION" \
  --secret-id "$SECRET_ID" --query SecretString --output text 2>/dev/null || echo '{}')"
MERGED="$(SECRET_PW="$PASSWORD" python3 -c '
import json, os, sys
current = json.loads(sys.argv[1] or "{}")
current["cognito_demo_username"] = "demo"
current["cognito_demo_password"] = os.environ["SECRET_PW"]
print(json.dumps(current))
' "$CURRENT")"

aws secretsmanager put-secret-value --region "$AWS_REGION" \
  --secret-id "$SECRET_ID" --secret-string "$MERGED" \
  --query VersionId --output text >/dev/null

echo "==> demo user password rotated and merged into ${SECRET_ID}"
