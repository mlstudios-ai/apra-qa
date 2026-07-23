#!/usr/bin/env bash
#
# Build the API image for linux/arm64 (the Lambda architecture) and push to ECR.
# Host-agnostic: identical result from macOS or Linux (CI) — the platform is pinned, not
# inherited from the host. Prints the pushed image digest; deploys reference ONLY that
# digest (never a mutable tag — the ECR repo enforces tag immutability).
#
# Usage:
#   scripts/build-push.sh                # tag = git sha (plus -dirty-<ts> if tree dirty)
#   NAME_PREFIX=apraqa AWS_REGION=ap-southeast-2 scripts/build-push.sh
#
# Output (last line, parseable):  IMAGE_DIGEST=sha256:...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

NAME_PREFIX="${NAME_PREFIX:-apraqa}"
AWS_REGION="${AWS_REGION:-ap-southeast-2}"
REPO_NAME="${NAME_PREFIX}-app"

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
REGISTRY="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
REPO_URL="${REGISTRY}/${REPO_NAME}"

# Immutable tags: unique per content. Clean tree = the commit sha; dirty tree gets a
# timestamp suffix so a rebuild never collides with the committed sha's image.
SHA="$(git -C "$REPO_ROOT" rev-parse --short HEAD)"
if ! git -C "$REPO_ROOT" diff --quiet HEAD -- "$REPO_ROOT/backend"; then
  TAG="${SHA}-dirty-$(date +%s)"
else
  TAG="${SHA}"
fi

echo "==> docker build (linux/arm64) ${REPO_URL}:${TAG}"
# --provenance/--sbom off: attestations turn the push into an OCI image index, which
# Lambda's CreateFunction rejects ("image manifest ... media type not supported").
docker build --platform linux/arm64 --provenance=false --sbom=false \
  -t "${REPO_URL}:${TAG}" "$REPO_ROOT/backend"

echo "==> login + push"
aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null

# An immutable repo rejects re-pushing an existing tag; same content = same digest, so
# reuse the already-pushed image rather than failing the deploy.
if ! docker push "${REPO_URL}:${TAG}" >/dev/null 2>&1; then
  echo "==> tag ${TAG} already in ECR (immutable) — reusing its digest"
fi

DIGEST="$(aws ecr describe-images --region "$AWS_REGION" --repository-name "$REPO_NAME" \
  --image-ids imageTag="$TAG" --query 'imageDetails[0].imageDigest' --output text)"

echo "==> pushed ${REPO_URL}:${TAG}"
echo "IMAGE_DIGEST=${DIGEST}"
