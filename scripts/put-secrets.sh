#!/usr/bin/env bash
#
# Push runtime secrets (Pinecone + Langfuse keys) from the local .env into the Secrets
# Manager secret created by Terraform (§2.8). Values never touch Terraform state, the
# repo, or the terminal output. Runs on macOS or Linux unchanged.
#
# Usage:
#   scripts/put-secrets.sh [secret-id]   # TF_ENV=dev (default) or prod
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
AWS_REGION="${AWS_REGION:-ap-southeast-2}"
TF_ENV="${TF_ENV:-dev}"  # TF_ENV=prod for the production stack

SECRET_ID="${1:-$("$SCRIPT_DIR/tf.sh" "$TF_ENV" output -raw app_secret_id)}"

# Parse .env with dotenv semantics (quotes, inline comments) — not `source`, which would
# execute arbitrary content. Only the three expected keys are read; nothing is printed.
# MERGES over the existing secret so keys owned by other scripts (the Cognito demo
# password from setup-demo-user.sh) survive.
CURRENT="$(aws secretsmanager get-secret-value --region "$AWS_REGION" \
  --secret-id "$SECRET_ID" --query SecretString --output text 2>/dev/null || echo '{}')"
PAYLOAD="$(python3 - "$REPO_ROOT/.env" "$CURRENT" <<'PY'
import json, sys

wanted = {"PINECONE_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"}
values = json.loads(sys.argv[2] or "{}")
found = set()
for line in open(sys.argv[1]):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, _, value = line.partition("=")
    key = key.strip()
    if key not in wanted:
        continue
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    elif " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    if value:
        values[key.lower()] = value
        found.add(key.lower())

missing = {k.lower() for k in wanted} - found
if missing:
    sys.exit(f"missing values in .env: {', '.join(sorted(missing))}")
print(json.dumps(values))
PY
)"

aws secretsmanager put-secret-value --region "$AWS_REGION" \
  --secret-id "$SECRET_ID" --secret-string "$PAYLOAD" \
  --query 'VersionId' --output text >/dev/null

echo "==> secret values set on ${SECRET_ID} (3 keys)"
