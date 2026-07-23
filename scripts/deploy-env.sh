#!/usr/bin/env bash
#
# Deploy one environment (§15): terraform apply (image by digest) → move the `live`
# alias to the newly published version → smoke test → AUTO-ROLLBACK the alias to the
# previous version if the smoke test fails (exit 1 so the pipeline stops).
#
# Usage:  scripts/deploy-env.sh <env> <sha256:digest>
# Runs identically from deploy.yml (deploy role via OIDC) and locally (deployer role).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV="${1:?usage: deploy-env.sh <env> <sha256:digest>}"
DIGEST="${2:?usage: deploy-env.sh <env> <sha256:digest>}"

echo "==> [$ENV] terraform apply (image ${DIGEST:7:12}…)"
"$SCRIPT_DIR/tf.sh" "$ENV" apply -auto-approve -input=false -no-color \
  -var "api_image_digest=${DIGEST}"

FN="$("$SCRIPT_DIR/tf.sh" "$ENV" output -raw api_lambda_name)"
APP_URL="$("$SCRIPT_DIR/tf.sh" "$ENV" output -raw app_url)"
FUNCTION_URL="$("$SCRIPT_DIR/tf.sh" "$ENV" output -raw function_url)"

PREV="$(aws lambda get-alias --function-name "$FN" --name live --query FunctionVersion --output text)"
NEW="$(aws lambda list-versions-by-function --function-name "$FN" --query "Versions[-1].Version" --output text)"

if [ "$PREV" != "$NEW" ]; then
  echo "==> [$ENV] alias live: v${PREV} -> v${NEW}"
  aws lambda update-alias --function-name "$FN" --name live --function-version "$NEW" \
    --query FunctionVersion --output text >/dev/null
else
  echo "==> [$ENV] alias live already at v${NEW}"
fi

echo "==> [$ENV] smoke test"
if ! "$SCRIPT_DIR/smoke.sh" "$APP_URL" "$FUNCTION_URL"; then
  echo "==> [$ENV] SMOKE FAILED — rolling alias back to v${PREV}"
  aws lambda update-alias --function-name "$FN" --name live --function-version "$PREV" \
    --query FunctionVersion --output text >/dev/null
  echo "==> [$ENV] rollback complete (live=v${PREV}); deploy FAILED"
  exit 1
fi

echo "==> [$ENV] deploy OK (live=v${NEW})"
