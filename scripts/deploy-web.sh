#!/usr/bin/env bash
#
# Build the Next.js static export and publish it to the env's S3 web bucket, then
# invalidate CloudFront (§5, §14). Same script locally and in deploy.yml.
#
# Usage:  scripts/deploy-web.sh <env>
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV="${1:?usage: deploy-web.sh <env>}"

echo "==> [$ENV] build frontend (static export)"
cd "$REPO_ROOT/frontend"
npm ci --no-audit --no-fund
npm run build   # -> out/

BUCKET="$("$SCRIPT_DIR/tf.sh" "$ENV" output -raw web_bucket)"
DIST="$("$SCRIPT_DIR/tf.sh" "$ENV" output -raw cloudfront_distribution_id)"

echo "==> [$ENV] sync out/ → s3://${BUCKET}"
# Hashed assets are immutable → cache forever. HTML is unhashed → always revalidate.
aws s3 sync out/ "s3://${BUCKET}/" --delete --exclude "*.html" \
  --cache-control "public,max-age=31536000,immutable"
aws s3 sync out/ "s3://${BUCKET}/" --exclude "*" --include "*.html" \
  --cache-control "public,max-age=0,must-revalidate" \
  --content-type "text/html; charset=utf-8"

echo "==> [$ENV] invalidate CloudFront ${DIST}"
aws cloudfront create-invalidation --distribution-id "$DIST" --paths "/*" \
  --query "Invalidation.Status" --output text

echo "==> [$ENV] frontend deployed"
