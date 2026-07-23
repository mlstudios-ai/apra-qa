#!/usr/bin/env bash
#
# Provision the demo user's password (§12): generate → set permanent in Cognito → merge
# into the app secret. The password lives in Cognito + Secrets Manager ONLY — never
# Terraform state, never the repo, never printed. Safe to re-run (rotates the password).
#
# Usage: scripts/setup-demo-user.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AWS_REGION="${AWS_REGION:-ap-southeast-2}"

POOL_ID="$("$SCRIPT_DIR/tf.sh" dev output -raw cognito_user_pool_id)"
SECRET_ID="$("$SCRIPT_DIR/tf.sh" dev output -raw app_secret_id)"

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
