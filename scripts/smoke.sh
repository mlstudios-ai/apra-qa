#!/usr/bin/env bash
#
# Deploy smoke test (PLAN Step 10 verification; reused by deploy.yml at Step 12):
#   1. GET /api/health over the public URL -> 200 with all components ok
#   2. POST /api/chat streams SSE token frames incrementally (not buffered)
#   3. NEGATIVE: the direct Function URL (no OAC signature) -> 403
#
# Usage:
#   scripts/smoke.sh                       # URLs from terraform outputs (dev)
#   scripts/smoke.sh <app-url> <function-url>
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

APP_URL="${1:-$("$SCRIPT_DIR/tf.sh" dev output -raw app_url)}"
FUNCTION_URL="${2:-$("$SCRIPT_DIR/tf.sh" dev output -raw function_url)}"

echo "==> [1/4] health: ${APP_URL}/api/health"
HEALTH="$(curl -sf --max-time 30 "${APP_URL}/api/health")"
echo "    ${HEALTH}"
echo "$HEALTH" | grep -q '"status":"ok"' || { echo "FAIL: health not ok"; exit 1; }

echo "==> [2/4] session: POST ${APP_URL}/api/session"
SESSION_BODY="{}"
SESSION_SHA="$(printf '%s' "$SESSION_BODY" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')"
SESSION="$(curl -sf --max-time 30 -X POST "${APP_URL}/api/session" \
  -H 'content-type: application/json' -H "x-amz-content-sha256: ${SESSION_SHA}" -d "$SESSION_BODY")"
TOKEN="$(printf '%s' "$SESSION" | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')"
SESSION_ID="$(printf '%s' "$SESSION" | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')"
REMAINING="$(printf '%s' "$SESSION" | python3 -c 'import json,sys; print(json.load(sys.stdin)["quota_remaining"])')"
echo "    session ${SESSION_ID:0:8}… quota=${REMAINING}"

echo "==> [3/4] streaming (authed): POST ${APP_URL}/api/chat"
# Count token frames; require the terminal done frame with a path. --no-buffer matters:
# a buffered proxy would deliver everything at once at the end (still >0 frames, so the
# incremental proof is the CloudFront read timeout + LWA response_stream config, but a
# missing done or zero tokens fails hard here).
BODY='{"message":"What are the minimum capital ratios under APS 110?","thread_id":"smoke-'"$(date +%s)"'"}'
# OAC + POST: Lambda rejects unsigned payloads, so the CLIENT must send the body's
# SHA-256 in x-amz-content-sha256 for CloudFront's SigV4 to validate (AWS docs, found
# live at Step 10). GETs need nothing. The frontend must do the same (Web Crypto).
BODY_SHA="$(printf '%s' "$BODY" | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')"
AUTH_ARGS=()
[ -n "$TOKEN" ] && AUTH_ARGS=(-H "x-auth-token: ${TOKEN}")  # OAC owns Authorization
STREAM="$(curl -sN --no-buffer --max-time 90 -X POST "${APP_URL}/api/chat" \
  -H 'content-type: application/json' -H "x-amz-content-sha256: ${BODY_SHA}" \
  -H "x-session-id: ${SESSION_ID}" "${AUTH_ARGS[@]}" -d "$BODY")"
TOKENS="$(printf '%s' "$STREAM" | grep -c '^event: token' || true)"
printf '%s' "$STREAM" | grep -q '^event: done' || { echo "FAIL: no done frame"; exit 1; }
[ "$TOKENS" -gt 0 ] || { echo "FAIL: no token frames"; exit 1; }
# The done frame is the authoritative outcome — an in-corpus smoke question MUST come
# back answered. (Gap found live: a guardrail false-positive blocked every prod answer
# and smoke still passed on frame counts alone.)
DONE_PATH="$(printf '%s' "$STREAM" | awk '/^event: done/{f=1;next} f&&/^data:/{print substr($0,7);exit}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin).get("path",""))')"
[ "$DONE_PATH" = "answered" ] || { echo "FAIL: done path='${DONE_PATH}', expected 'answered'"; exit 1; }
echo "    ${TOKENS} token frames + done frame (path=answered)"

echo "==> [4/4] negatives: direct Function URL 403; unauthed chat 401"
CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "${FUNCTION_URL}api/health")"
[ "$CODE" = "403" ] || { echo "FAIL: direct Function URL returned ${CODE}, expected 403"; exit 1; }
if [ -n "$TOKEN" ]; then  # auth enabled (deployed) — a request without a token must 401
  CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 -X POST "${APP_URL}/api/chat" \
    -H 'content-type: application/json' -H "x-amz-content-sha256: ${BODY_SHA}" -d "$BODY")"
  [ "$CODE" = "401" ] || { echo "FAIL: unauthed chat returned ${CODE}, expected 401"; exit 1; }
fi
echo "    403 + 401 as required"

# Drill hook (PLAN Step 12): SMOKE_FORCE_FAIL=1 fails AFTER all real checks pass, to
# prove the deploy pipeline's auto-rollback without shipping a broken build.
if [ "${SMOKE_FORCE_FAIL:-0}" = "1" ]; then
  echo "==> SMOKE_FORCE_FAIL=1 — forced failure (rollback drill)"
  exit 1
fi

echo "==> smoke PASSED"
