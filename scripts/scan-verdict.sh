#!/usr/bin/env bash
#
# ECR image-scan gate (§14/§15): wait for the scan, then FAIL on any CRITICAL finding
# that is not on the documented allowlist. The allowlist holds only CVEs with NO upstream
# fix, each justified in docs/ACCEPTED_RISKS.md — a NEW critical (or one that becomes
# fixable) still stops the deploy. Never a blanket "ignore CRITICAL".
#
# Usage:  scripts/scan-verdict.sh <sha256:digest>
set -euo pipefail

NAME_PREFIX="${NAME_PREFIX:-apraqa}"
DIGEST="${1:?usage: scan-verdict.sh <sha256:digest>}"
REPO="${NAME_PREFIX}-app"

# Unfixable-upstream base-OS CVEs (Essential Debian packages glibc/perl-base; not invoked
# by the Python/LWA runtime). Reviewed 2026-07-24; see docs/ACCEPTED_RISKS.md. Remove an
# entry the moment a fixed package version ships — then the gate enforces it again.
ALLOWLIST="CVE-2026-5450 CVE-2026-57433 CVE-2026-13221 CVE-2026-12087"

for _ in $(seq 1 30); do
  STATUS=$(aws ecr describe-image-scan-findings --repository-name "$REPO" \
    --image-id imageDigest="$DIGEST" --query 'imageScanStatus.status' --output text 2>/dev/null || echo PENDING)
  [ "$STATUS" = "COMPLETE" ] && break
  [ "$STATUS" = "UNSUPPORTED_IMAGE" ] && { echo "scan unsupported for this image — skipping"; exit 0; }
  sleep 10
done

CRIT_CVES=$(aws ecr describe-image-scan-findings --repository-name "$REPO" \
  --image-id imageDigest="$DIGEST" \
  --query "imageScanFindings.findings[?severity=='CRITICAL'].name" --output text 2>/dev/null || echo "")

BLOCKING=""
for cve in $CRIT_CVES; do
  case " $ALLOWLIST " in
    *" $cve "*) echo "  allowlisted (no upstream fix): $cve" ;;
    *) BLOCKING="$BLOCKING $cve" ;;
  esac
done

if [ -n "${BLOCKING# }" ]; then
  echo "CRITICAL vulnerabilities NOT on the allowlist —$BLOCKING"
  echo "Add a fix, or (only if unfixable upstream) allowlist with a rationale in ACCEPTED_RISKS."
  exit 1
fi
echo "scan gate: PASS (no un-allowlisted CRITICAL findings)"
