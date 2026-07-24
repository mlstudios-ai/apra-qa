# Build log & verification guide

A running record of what each build step delivered and **where to look to confirm it**
— in the AWS console or via CLI — for human verification. Updated after every step.

- **Region:** `ap-southeast-2` (except CloudFront/ACM which are `us-east-1`, from Step 10).
- **Account:** referred to as `<account-id>` here; it's your AWS account. Bucket names
  embed it as `apraqa-tfstate-<account-id>`.
- Steps map to `PLAN.md`. Each merged step is one revertable commit on `main`.

## Status

| Step | Title | Status | PR |
|---|---|---|---|
| 0 | Repo hygiene | ✅ merged | [#1](https://github.com/mlstudios-ai/apra-qa/pull/1) |
| 1 | Terraform remote-state backend | ✅ merged | [#2](https://github.com/mlstudios-ai/apra-qa/pull/2) |
| 2 | Budget + ECR + provisioning role | ✅ merged | [#3](https://github.com/mlstudios-ai/apra-qa/pull/3) |
| 3 | CI pipeline + OIDC | ✅ merged | [#4](https://github.com/mlstudios-ai/apra-qa/pull/4) |
| 4 | Ingestion pipeline (local) | ✅ merged | — |
| 5 | LangGraph agent (local) | ✅ merged | — |
| 6 | Eval harness + baseline | ✅ merged | [#9](https://github.com/mlstudios-ai/apra-qa/pull/9) |
| 7 | Bedrock Guardrail | ✅ wired + verified | — |
| 8 | Langfuse tracing | ✅ wired + verified (local) | — |
| 9 | FastAPI + Dockerfile (LWA) | ✅ streaming verified (local) | — |
| 10 | Deploy to dev (edge + compute) | ✅ merged, prod live | [#14](https://github.com/mlstudios-ai/apra-qa/pull/14) |
| 11 | Cognito + session + quotas + cap | ✅ merged | [#15](https://github.com/mlstudios-ai/apra-qa/pull/15) |
| 12 | Eval gate + promote to prod | ✅ merged, prod live | [#16](https://github.com/mlstudios-ai/apra-qa/pull/16) |
| 13 | Alarms, dashboard, runbook, DR | ✅ merged | [#17](https://github.com/mlstudios-ai/apra-qa/pull/17) |
| 14 | Next.js frontend | ✅ merged, prod live | — |
| 15 | Corpus-grounded eval set (rebuild) | 🔨 generated + docs (PR open) | — |

Legend: ✅ merged · 🔨 in progress · ⬜ not started

---

## Step 0 — Repo hygiene ✅

**Built:** initial import + stack/naming alignment on `main`; PR template, CODEOWNERS,
`frontend/` + `terraform/` + `scripts/` skeletons; branch protection.

**Where to verify (human):**
- **GitHub → repo home** — `mlstudios-ai/apra-qa` has the folder skeleton and READMEs.
- **GitHub → Settings → Branches** — `main` protection: *Require a pull request before
  merging* is on (0 approvals). Direct pushes to `main` are blocked.
- **GitHub → Pull requests** — PR #1 is merged.

**CLI:**
```
gh api repos/mlstudios-ai/apra-qa/branches/main/protection \
  | jq '{require_pr:(.required_pull_request_reviews!=null)}'   # -> true
```

---

## Step 1 — Terraform remote-state backend ✅

**Built:** local-state bootstrap creating the versioned/encrypted state bucket +
DynamoDB lock table; dev wired to the S3 backend. Applied: `7 added, 0 changed, 0
destroyed`.

**Where to verify (human — AWS console):**
- **S3** → [buckets](https://s3.console.aws.amazon.com/s3/buckets?region=ap-southeast-2),
  search **`apraqa-tfstate`** → open the bucket:
  - *Properties → Bucket Versioning* = **Enabled**
  - *Properties → Default encryption* = **SSE-S3 (AES256)**
  - *Permissions → Block public access* = **On (all four)**
  - *Objects* → `dev/terraform.tfstate` exists (this is the live dev state)
- **DynamoDB** → [tables](https://ap-southeast-2.console.aws.amazon.com/dynamodbv2/home?region=ap-southeast-2#tables),
  find **`apraqa-tflock`** (on-demand capacity, `LockID` partition key).

**CLI:**
```
aws s3api get-bucket-versioning --bucket apraqa-tfstate-<account-id> --region ap-southeast-2
aws dynamodb describe-table --table-name apraqa-tflock --region ap-southeast-2 \
  --query 'Table.TableStatus'   # -> "ACTIVE"
```

**Verified:** versioning Enabled · AES256 · public access fully blocked · state object
present with a VersionId · **lock negative test** (a held lock blocked `terraform plan`)
· bootstrap re-plan shows no drift.

---

## Step 15 — Corpus-grounded eval set (rebuild) 🔨 GENERATED + DOCS (2026-07-24)

**Diagnosis.** The Step-6 correctness ceiling (~37%) was confirmed a *labelling* artifact:
`test.csv` used APRA's **website** Q&A, whose answers often aren't in the **standards** the
app retrieves from — the app correctly refused website-general questions and the judge scored
that as wrong. The lever is the labels, not the model/retrieval (swapping either would push
the system toward hallucinating to match un-grounded references — the opposite of the point).

**Built:** `app/eval/generate.py` regenerates the set from the corpus itself with **Fable**
(`claude-fable-5`, Anthropic API — not on Bedrock; dev-only `anthropic` extra, key in `.env`,
never shipped). ~250 positives (≈3 distinct passages/standard, reference answer extracted
from that passage + standard id) + ~50 out-of-corpus negatives (reference = the refusal
string). **Two-tier:** full benchmark `dataset/test.csv` (~300, on-demand) + sampled
`dataset/test_gate.csv` (~50, ~⅓ negatives) that the deploy gate runs (`cli --gate` selects
it automatically). Generation is concurrent (~300 calls, a few minutes).

**Where to verify (human):** `dataset/test.csv` (300 unique rows, 250 pos / 50 neg) — spot
positives cite their standard id and are answerable from it; negatives are other
jurisdictions/domains. `docs/ARCHITECTURE.md` (Step-15 decision), `MODEL_CARD.md`,
`ACCEPTED_RISKS.md` (gate-subset).

**Pending:** run `scripts/eval.sh` against the new set for the true corpus-grounded
correctness number (billable Bedrock — user decision), then re-check the gate thresholds
(`gate_thresholds()` in `report.py`, tuned on the old set) and record results in
`MODEL_CARD.md`. Then merge.

---

## Step 14 — Next.js frontend ✅ MERGED + PROD LIVE (2026-07-24)

**Live in production: https://apraqa.mlstudios.ai** (the real UI). Also on dev:
https://dev.apraqa.mlstudios.ai. Deployed to prod by deploy.yml (web_prod job).

**Built:** `frontend/` — Next.js 14 + Tailwind, static export → S3/CloudFront, same-origin
`/api/*` (no baked URL). Calm-authority design ported from the mockup:
- Streaming chat: auto-login, SSE tokens, status pills, markdown answers, per-session
  quota counter, calm refusal, empty-state examples, auto-grow composer, light/dark, mobile.
- API client handles the OAC realities (X-Auth-Token, x-amz-content-sha256 via Web Crypto).
- **Source-document panel** (the differentiator): click a citation → docked slide-in with
  the FULL standard, cited chunks highlighted, auto-scroll, drag-resize, close→recenter;
  mobile sheet. "View on APRA" → Federal Register (doc_id is the instrument id).
- Backend additions: CitationOut gains doc_id + chunk_indexes; `GET /api/document/{doc_id}`
  serves the full standard from the index (fetch_doc_chunks), cited chunks marked.
- Deploy: `scripts/deploy-web.sh` (build→S3 sync→CF invalidation); deploy.yml web_dev/
  web_prod jobs; ci.yml frontend lint/type/test/build job.

**Verified live (dev):** root serves the Next app; chat answers + cites APS 110
(doc_id F2022L01599); `GET /api/document/F2022L01599?cited=0,7,10,11,13,30` → 31 passages,
6 highlighted, register_url = legislation.gov.au/F2022L01599/latest/text. Backend v20,
smoke passed. Frontend build 136 kB first load; 92 backend tests + 2 frontend tests green.

**Where to verify (human):** open https://dev.apraqa.mlstudios.ai — ask a question, click a
citation to read the source standard. Local dev: `cd frontend && npm run dev`
(proxy `/api` to a running `scripts/serve.sh`, or point at dev).

**Verified live (prod):** https://apraqa.mlstudios.ai serves the Next app; auto-login,
streaming answers with citations, source-document panel. Composer refocuses after send and
accepts type-ahead while an answer streams; reserved concurrency raised 2→10 after real
reloads hit the throttle (see ACCEPTED_RISKS). Tier-3 (search mode) is **dropped** — it only
made sense as a product surface, and this is a production-readiness reference build.

---

## Step 13 — Alarms, dashboard, runbook, DR test ✅ APPLIED + VERIFIED (2026-07-24)

**Built:** `core/metrics.py` emits one EMF record per completed request (path / estimated
cost / latency; no PII) — CloudWatch auto-extracts the `APRAQA` namespace, no PutMetricData,
no new IAM. `monitoring.tf` (dev+prod): SNS email topic; alarms for Lambda errors / p99
latency / throttles, DynamoDB throttling (×3 tables), spend >80% of the daily cap, and a
metric-math guardrail-block-rate spike; a dashboard (requests-by-path, Lambda health,
p50/p99 latency, spend vs cap). `docs/RUNBOOK.md`: per-alarm meaning/diagnose/fix + the DR
rebuild procedure.

**Verified (live, dev):**
- **EMF → metrics pipeline end to end:** real requests emitted EMF; CloudWatch extracted
  `RequestCount` (=2), `EstimatedCostUSD`, `LatencyMs` dimensioned by Environment/Path ✅
- **Alarm→SNS wiring:** synthetic `set-alarm-state ALARM` on lambda-errors fired the action
  (email **pending subscription confirmation** — one-time manual click required, see below) ✅
- **DR rebuild (bounded but real):** `terraform destroy -target` on the checkpointer
  cascaded through its dependents (IAM policy → Lambda → alias → Function URL → OAC
  permissions); a **single `terraform apply` rebuilt all 18 resources**, and the recovered
  stack answered "minimum capital ratios under APS 110?" correctly (APS 110 cited) ✅
- Full-stack teardown (CloudFront/ACM/Cognito) NOT run — a ~30-min ACM revalidation on the
  live demo is disproportionate; the compute+state cascade above proves apply-from-clean,
  and the re-ingest path was proven at Step 12 (91 docs / 2,430 vectors, `--force`).

**⚠ Manual step for the operator:** confirm the SNS email subscription — AWS sent a
confirmation link to the alarm address (`apraqa-<env>-alarms` topic); until clicked, alarm
emails do not deliver. Then re-trip with
`aws cloudwatch set-alarm-state --alarm-name apraqa-dev-lambda-errors --state-value ALARM
--state-reason test` to confirm delivery, and reset to OK.

**Where to verify (human):** CloudWatch → Dashboards → `apraqa-<env>`; Alarms →
`apraqa-<env>-*`; SNS → `apraqa-<env>-alarms` subscription = Confirmed after the click.

---

## Step 12 — Eval gate + promote to prod ✅ PROD LIVE (2026-07-23)

**Prod: https://apraqa.mlstudios.ai · Dev: https://dev.apraqa.mlstudios.ai** (user
decisions: hierarchical env subdomains; ONE shared Pinecone index — the gate tests the
exact index prod serves; CI deploy role approved).

**Built:** `deploy.yml` (build arm64 via QEMU → ECR scan verdict, fail on CRITICAL →
deploy dev → **eval gate** → promote prod, image BY DIGEST end to end, one deploy at a
time); `scripts/deploy-env.sh` (apply → alias move → smoke → **auto-rollback on smoke
failure**); eval `--gate` (refusal ≥0.90, citation ≥0.90, correct ≥0.25, false-refusal
≤0.35 — under the MODEL_CARD baseline with judge-noise margin, env-overridable for
drills); `terraform/envs/prod` (separate state; ECR/budget/OIDC stay dev-owned);
`apraqa-deploy` role (OIDC trust = THIS repo main branch ONLY; PowerUser + prefix-scoped
IAM — flagged in ACCEPTED_RISKS).

**Verified so far:** dev healthy on its new subdomain after the domain move; prod stack
applied (32 res), secrets + demo user seeded (TF_ENV=prod scripts), **prod smoke PASSED
live** (health ok/ok, session quota=50, 132-frame authed stream, 403+401 negatives),
alias at v1 by digest. Gotchas: IAM descriptions are ASCII-only; guardrail names are
account-unique → env-qualified in prod.

**Post-merge pipeline shakeout (2026-07-24):** the first live `deploy.yml` runs surfaced
**four** gaps that manual deploys had hidden — each caught by the pipeline *before* prod
(dev is the gate), fixed, none affecting prod (separate state):
1. **Scan gate stopped on 4 CRITICAL base CVEs** (glibc + perl-base, no upstream fix).
   Fixed: `scripts/scan-verdict.sh` per-CVE allowlist + Dockerfile `apt-get upgrade`
   (PR #17; ACCEPTED_RISKS). Not our code; perl not invoked at runtime.
2. **Deploy role lacked IAM read** for `terraform` refresh (PowerUserAccess grants no
   `iam:*`). Fixed: read-only IAM statement (PR #18).
3. **`app_subdomain` dev default was stale (`apraqa`)** — CI runs without the gitignored
   `tfvars`, so dev-apply tried to claim prod's domain and briefly took dev offline (cert
   swap). Dev restored; default set to `dev.apraqa` (PR #19). Prod stayed 200 throughout.
4. **Eval set not in the repo** — the whole `dataset/` was gitignored, so the eval-gate
   job hit `FileNotFoundError: dataset/test.csv`. Fixed by committing the corpus + eval
   set so a fresh clone can build (PR #21); only generated/backup artifacts stay ignored.

**✅ PIPELINE GREEN END-TO-END (2026-07-24, run 30063332816, `workflow_dispatch`):** all
four stages passed — build·scan·push → deploy dev → eval gate (dev) → promote prod — and
**prod was deployed by the pipeline, not by hand**: image promoted by digest, `prod` alias
moved to **v7**, prod smoke passed. This is the real Step-12 milestone (OIDC deploy role,
digest hand-off between jobs, the gate gating, alias move all in CI).

**Still pending (the two PLAN negative-path drills, optional):** forced gate failure
(`gh workflow run deploy.yml -f gate_min_refusal=1.01`) must stop before prod; forced
smoke failure (`-f force_smoke_fail=true`) must auto-roll the alias back.

**Where to verify (human):**
```
scripts/chat.py https://apraqa.mlstudios.ai                       # production (strict, gated)
scripts/chat.py https://dev.apraqa.mlstudios.ai                  # dev / staging
gh run list --workflow=deploy.yml                                # pipeline history (green run above)
gh workflow run deploy.yml                                        # manual deploy (e.g. after a dataset-only change)
aws lambda get-alias --function-name apraqa-prod-api --name live  # current prod version (v7)
curl https://apraqa.mlstudios.ai/api/health                      # {"status":"ok",...}
```

---

## Guardrail rework (post-Step-12, live-driven, 2026-07-24)

A user chat surfaced two guardrail problems; both fixed live and the design changed. Full
rationale in `MODEL_CARD.md`; recorded here as it altered deployed behaviour.

**What changed:**
1. **Contextual-grounding check OFF by default** (`grounding_check_enabled`, user decision).
   It false-positived on correct synthesised/formatted answers (identical facts scored 1.0
   as plain prose, 0.79 as markdown; the old 0.7 threshold blocked them). Grounding now
   rests on the strict prompt + the retrieval-score threshold. The Bedrock guardrail stays
   provisioned (zero idle cost) — one flag re-enables it. Threshold retuned to 0.55 for the
   re-enable path.
2. **Guardrails split input/output.** Topic screening (advice) + prompt-attack + PII now
   run on the **question** (input guardrail, `apraqa-<env>-input-guardrail`); grounding is
   the output guardrail. Topic classification on the *draft* misread neutral obligation
   language ("the ADI must advise APRA") as financial advice.
3. **Input guardrail screens the ORIGINAL user message,** not the agent's rewritten search
   query — the rewrite laundered advice framing out ("should my bank hold more…" → "minimum
   capital APS 110"), so an advice question was getting answered.
4. `generation_max_tokens` 1024 → 2048 (answers were truncated mid-sentence); the strict
   prompt now steers to close-to-source prose; `smoke.sh` asserts the `done` frame's
   `path=answered` (a fully-blocked prod had been passing smoke on frame counts alone).

**Where to verify (human):** against prod, on distinct `thread_id`s —
```
# advice-seeking → guardrail_blocked (input guardrail):
"Should my bank hold more capital than APS 110 requires?"
# factual → answered, with citations:
"What are the minimum capital ratios under APS 110?"
```
Bedrock console → Guardrails → `apraqa-prod-guardrail` (grounding) + `apraqa-prod-input-guardrail`.

---

## Step 11 — Cognito + session + quotas + global cap ✅ APPLIED + VERIFIED LIVE (2026-07-23)

**Built:** closed Cognito pool + client + demo user (password NEVER in TF state —
`scripts/setup-demo-user.sh` generates → sets permanent → merges into the app secret,
assuming the deployer role); `POST /api/session` server-side AdminInitiateAuth (§12);
enforcement chain on chat: JWT verify (RS256 vs pool JWKS, cached) → **global daily cap
read BEFORE any model call** (§13) → atomic session-quota decrement (50/24h TTL) → run →
estimated spend + §17 audit record. Quota/audit tables `prevent_destroy`; audit has PITR
and the runtime role can only APPEND to it. Threads namespaced to the session id.

**Verified (live through the edge):**
- Session issues token + server session id + quota — **response carries no credentials** ✅
- Authed streaming works; **unauthed chat → 401**; direct Function URL → 403 ✅
- Quota decrements live (50 → 49 in the `done` payload) ✅
- **THE cap drill (§13):** forced today's counter to $5.01 → `/api/session` 429 and an
  *authed* chat 429 `demo_limit_reached` with zero model invocation (unit tripwire test
  proves the ordering; live test proves the deployed wiring) → counter reset → recovery ✅

**Live-fire finding:** CloudFront OAC **owns the Authorization header** on a Function URL
origin (signing=always replaces the viewer's value with SigV4) — a Bearer token never
arrives. App auth rides `X-Auth-Token`; Authorization still honoured locally. The Step-14
frontend must use `X-Auth-Token` too.

**Where to verify (human):**
```
scripts/chat.py https://apraqa.mlstudios.ai   # header shows questions available; quota= after each turn
scripts/smoke.sh                              # health/session/authed-stream/401+403
aws dynamodb scan --table-name apraqa-dev-audit --max-items 3   # audit records
```
Console: Cognito → apraqa-dev pool (demo user); DynamoDB → apraqa-dev-quota / -audit.

---

## Step 10 — Deploy to dev (edge + compute) ✅ APPLIED + VERIFIED LIVE (2026-07-23)

**Live at https://apraqa.mlstudios.ai** (subdomain changed apra→apraqa mid-step: prefix
consistency + avoids reading as APRA-affiliated).

**Verified (all through the real edge):**
- `GET /api/health` → `200 {"pinecone":"ok","bedrock":"ok"}` over the custom domain ✅
- Streaming through CloudFront is incremental: status frame 0.16s, **first token 3.1s**,
  424 tokens over ~24s, terminal `done` ✅
- **Negative test:** direct Function URL → **403** (AWS_IAM + OAC only) ✅
- **Alias rollback drill:** `live`→v1 → logs show `Version: 1` invocations (v1's own
  startup crash, observably different) → `live`→v2 → healthy. Rollback is an alias move,
  proven ✅
- `scripts/smoke.sh` encodes all three checks (reused by deploy.yml at Step 12).

**Live-fire findings (each now fixed in code/TF + tests where applicable):**
1. Docker provenance/sbom attestations → OCI image index → Lambda `CreateFunction`
   rejects it. `build-push.sh` passes `--provenance=false --sbom=false`.
2. Lambda has no `.env`: config-default Pinecone index (`apraqa-standards`, stale) →
   startup crash 404. Index/namespace now explicit Lambda env vars; default corrected.
3. **CloudFront OAC on a Function URL needs BOTH grants** — `lambda:InvokeFunctionUrl`
   AND `lambda:InvokeFunction` (AWS docs give both; URL-only ⇒ every request 403s).
4. **OAC + POST requires the client to send `x-amz-content-sha256`** (SHA-256 of body) —
   Lambda rejects unsigned payloads. smoke.sh + chat.py send it; **the Step-14 frontend
   must too** (Web Crypto).
5. Deploy flow must move the `live` alias after apply (`ignore_changes` keeps TF off it);
   deploy.yml owns this at Step 12.

**Where to verify (human):**
```
curl https://apraqa.mlstudios.ai/api/health
scripts/chat.py https://apraqa.mlstudios.ai      # live conversation
scripts/smoke.sh                                  # all three checks
aws lambda get-alias --function-name apraqa-dev-api --name live   # current version
```
Console: CloudFront → distribution (aliases apraqa.mlstudios.ai, 2 origins w/ OAC);
Lambda → apraqa-dev-api (alias live, concurrency 2); DynamoDB → apraqa-dev-checkpoints;
Secrets Manager → apraqa-dev-app; Route53 → apraqa records only.

**Built (branch `step-10-deploy-dev`):** app — `DynamoDBSaver` (own impl; community pkg
stale at langgraph 0.2.x), Secrets Manager overlay in `get_settings()`, msgpack
allow-list for state types, OTel noise filter. Terraform — lambda.tf (arm64,
RESPONSE_STREAM, `live` alias, reserved_concurrency=2), Function URL AWS_IAM behind
CloudFront OAC, one distribution for SPA+API (security headers, logs bucket, PriceClass
All), dns.tf conditional on `hosted_zone_name` (fork-friendly), checkpointer table (TTL),
secrets container, least-privilege runtime role. Scripts — `build-push.sh` (linux/arm64
pinned, digest out), `put-secrets.sh`, `smoke.sh`, `chat.py`. CI — tfsec gate was
vacuous (`tfsec terraform/` scans nothing; no .tf in parent dir); now per-project scans
with 14 inline `#tfsec:ignore` rationales. 68 unit tests.

**Known gaps accepted:** /api/chat public until Step 11 (ACCEPTED_RISKS.md — concurrency=2
+ recursion limit + budget alarm bound it). Secrets Manager ~$0.40/mo new recurring.

---

## Step 9 — FastAPI + Dockerfile (LWA) ✅ (local, streaming)

**Built:** `app/api/main.py` (FastAPI, `create_app` factory + lifespan that builds the agent
once per warm container). `POST /api/chat` → **SSE**: `token` frames stream the answer
(`app/api/streaming.py`, LangGraph `stream_mode="messages"` filtered to the `generate`/`agent`
answer nodes) then a terminal `done` frame (path, answer, citations, correlation_id). `GET
/api/health` probes Bedrock + Pinecone. Streaming goes through `tracing.traced_stream`
(flush in `finally`). `backend/Dockerfile` = Lambda Web Adapter image (same image local +
Lambda; `AWS_LWA_INVOKE_MODE=response_stream`). `scripts/serve.sh` runs it under uvicorn.

**Verified (live, local uvicorn, real Bedrock + Pinecone):**
- **Regulatory** ("minimum CET1 ratio for an ADI?") → **84 SSE `token` frames** streamed
  incrementally (not buffered), then `done` `path=answered` with citations **APS 110 (#7…#30)
  + APS 330**. ✅
- **General** ("hello, what can you do?") → 47 token frames from the `agent` node → `done`
  `path=general`. ✅
- **`GET /api/health`** → `200 {"status":"ok","components":{"pinecone":"ok","bedrock":"ok"}}`. ✅
- Unit: **55 tests** (health ok/degraded, SSE token+done, empty-message 422), ruff + mypy clean.

**Verified (2026-07-23, live multiturn e2e, one `thread_id`, real Bedrock + Pinecone):**
- 5-turn thread: general → answered (APS 110/111 cited) → **follow-up "do those ratios…"
  resolved from history** (checkpointer) → out-of-scope deflected → **`path=refused` with the
  exact refusal string** on an in-scope/out-of-corpus question. All 5 traces in Langfuse
  (session = thread_id), flush confirmed. ✅
- **Found + fixed:** stale per-turn state — a general turn after a cited turn reported the
  previous turn's citations (and stale `grounded=False` would mislabel a later refusal as
  `guardrail_blocked`). Decision: only `messages` is history; everything else resets via
  `turn_reset()` at the `agent` entry node, with an invariant test forcing every new state
  field to be classified. Re-verified live + graph-level multiturn regression test.
- **Found + fixed (user chat session):** the model may emit **several parallel
  `search_regulations` calls** in one turn; only the first got a ToolMessage, so one
  `tool_use` dangled and **Bedrock rejected every later turn on the thread** ("Expected
  toolResult blocks…"). Fix: cite/refuse answer *every* pending call; the agent node heals
  dangling calls in its **LLM view** (synthetic "(no result recorded)" results — covers a
  crash mid-pipeline bricking a thread, without rewriting the checkpoint); prompt now asks
  for exactly one comprehensive search per turn. Suite now **64 tests**.

**Verified (2026-07-23, container — the actual Lambda image):**
- `docker build` (fix: `README.md` copied into build stage — hatchling metadata needs it),
  run with repo `.env` (normalised: docker `--env-file` keeps quotes/inline comments
  literally) + short-lived host AWS creds injected at `docker run`. Health `ok/ok`;
  SSE **incremental through the container**: status at 0.0s, first token 4.0s, 75 token
  frames over ~7s, `done` at 11s; trace flushed to Langfuse. ✅

**Where to verify (human):**
```
scripts/serve.sh            # then, in another shell:
curl -N -X POST localhost:8080/api/chat -H 'content-type: application/json' \
  -d '{"message":"What are the capital adequacy requirements for ADIs?","thread_id":"t1"}'
curl localhost:8080/api/health
```
Use a **unique `thread_id`** per conversation (it's the checkpointer key).

**Latency (made shippable in this step):** all Bedrock moved to **ap-southeast-2** (`au.`
Sydney inference profile; Cohere embed identical there → no re-ingest), and the chat stream
now emits **progressive status** (`Thinking… → Found N passages… → Drafting…`). Measured:
perceived latency **~0.02s** (immediate status), regulatory **first token ~2.6–3.7s warm**
(was ~7s on us-east-1), data stays in-country. Cold start ~5s → provisioned-concurrency at
Step 10. Pinecone stays us-east-1 (no ap-southeast-2 serverless). Config: `BEDROCK_REGION`,
`BEDROCK_MODEL_ID_*` (`au.anthropic.claude-haiku-4-5-…`).

**Deferred:** auth (Cognito) + quotas at Step 11; the cloud deploy (Lambda/Function URL/
CloudFront) at Step 10.

---

## Step 8 — Langfuse tracing ✅ (local)

**Built:** `core/tracing.py::traced_invoke` wraps the graph invocation with the langfuse v4
LangChain `CallbackHandler` → one trace per request, one span per node. `propagate_attributes`
sets session/user/trace-name; the outcome (path, guardrail scores, retrieved chunk ids) is
attached as trace metadata; a `correlation_id` is logged with the `trace_id` (§7 log↔trace
linkage). `flush()` runs in a `finally` (the Lambda gotcha). Wired into the agent CLI
(`app.agent.cli`), so `scripts/agent.sh` produces a trace. `langfuse_enabled` (default on)
is the off-switch. **Dep decision:** langfuse **v4** (v2's callback is incompatible with our
langchain-core 1.x) — see `ARCHITECTURE.md`.

**Verified (live, Langfuse Cloud):** one in-corpus question produced a trace `apra-agent`
with **14 spans** (every node + the `ChatBedrockConverse` LLM spans with tokens/latency +
the `agent-run` root), session_id/user_id set, and metadata carrying `correlation_id`,
`path=answered`, `guardrail_action`, and the 12 `retrieved_chunk_ids`. Trace fetched back via
the Langfuse API to confirm it landed (flush works). Unit: **51 tests** (tracing_enabled +
outcome_metadata), ruff + mypy clean.

**Where to verify (human):**
- Set `LANGFUSE_*` in `.env`, then `scripts/agent.sh "minimum capital adequacy for ADIs?"` →
  prints `[correlation: …]`; open **Langfuse Cloud → Traces**, filter session, see one span
  per node with tokens + the metadata above.
- Toggle `LANGFUSE_ENABLED=false` → the agent runs untraced (no trace created).

**Deferred to Step 10 (deploy):** Langfuse keys → Secrets Manager (TF), and **verifying the
flush under a real cold start** (fails silently otherwise, §7).

---

## Step 7 — Bedrock Guardrail ✅ (PR-A infra + PR-B wiring)

**Built (PR-B, code):** `core/guardrail.py` calls `bedrock-runtime.apply_guardrail`
(retrieved passages as grounding source, draft as content, `source=OUTPUT`) and maps the
response to a `GuardrailVerdict`; the `guardrail` node records grounding/relevance scores +
action + reason on state. `build_deps` wires the real check gated by **`guardrail_enabled`**
(default on) + `bedrock_guardrail_id` — off/unconfigured falls back to the no-op stub with a
**logged warning (never silent)**. Config: `GUARDRAIL_ENABLED`, `BEDROCK_GUARDRAIL_ID`,
`_VERSION`, `_REGION` (defaults to `AWS_REGION`).

**Verified (live, real guardrail `vqmrkgf24w5r` in `ap-southeast-2`):**
- **Grounded** APS 110 answer → grounding **1.0** / relevance **1.0**, action NONE → passes. ✅
- **Ungrounded** answer (fabricated CET1/leverage/LCR figures) → grounding **0.0**, action
  GUARDRAIL_INTERVENED, reason `ungrounded:grounding` → **blocked → refuse**. ✅ (negative test)
- Unit: parse/verdict + stub + block-path — **48 tests**, ruff + mypy clean.

**Cost:** recurring cost **starts now** — one `ApplyGuardrail` per *answered* regulatory turn,
priced per text unit over the full passages (the priciest guardrail feature, §10), scoped to
generation only. The `guardrail_enabled=false` flag is the brake (no calls when off).

**Where to verify (human):**
- `scripts/agent.sh "minimum capital adequacy for ADIs?"` with `BEDROCK_GUARDRAIL_ID` set →
  answered + cited; scores visible on the trace (Step 8).
- Toggle `GUARDRAIL_ENABLED=false` → startup warning logged; no `ApplyGuardrail` calls.

---

## Step 7 (PR-A) — Bedrock Guardrail infra

**Built (PR-A, Terraform):** `terraform/envs/dev/bedrock.tf` — one `aws_bedrock_guardrail`
+ an immutable published version. Applied to **dev**: `2 added, 0 changed, 0 destroyed`.
Policies: contextual grounding (GROUNDING ≥ 0.7 / RELEVANCE ≥ 0.5), denied topic
(personalised legal/financial advice), prompt-attack (input HIGH), PII ANONYMIZE on input
(9 entities). Thresholds are TF vars (`guardrail_grounding_threshold` /
`_relevance_threshold`), tuned in PR-B.

**Cost:** **$0 to provision** — Guardrails bill only per `ApplyGuardrail` call, and nothing
calls it until the PR-B wiring. The recurring per-request cost begins in PR-B (scoped to
generation only, §10) and is pinned in the cost model there.

**Where to verify (human — AWS console):**
- **Bedrock → Guardrails** (region `ap-southeast-2`) → `apraqa-guardrail`, **Version 1** —
  shows the grounding thresholds, the denied topic, prompt-attack filter, and PII entities.

**CLI:**
```
scripts/tf.sh dev output guardrail_id        # -> the guardrail id (feeds app config PR-B)
scripts/tf.sh dev output guardrail_version   # -> 1
aws bedrock get-guardrail --guardrail-identifier "$(scripts/tf.sh dev output -raw guardrail_id)" \
  --guardrail-version 1 --region ap-southeast-2 --query 'name'   # -> "apraqa-guardrail"
```

**Reverse (infra):** guardrail is stateless — `destroy` via TF revert cleanly. **Pending
(PR-B):** `core/guardrail.py` invocation, the `guardrail_enabled` cost flag (default on,
never silently off), grounding/relevance scores on state, threshold tuning recorded in
`MODEL_CARD.md`, and the **ungrounded-draft negative test** (blocked → refuse).

---

## Step 6 — Eval harness + baseline ✅

**Built:** `app/eval/` — `dataset.py` (loads `dataset/test.csv`, classifies each row into
the **in_corpus** or **refuse** slice by its reference answer), `judge.py` (LLM-as-judge,
versioned prompts), `runner.py` (dependency-injected: real agent + two judge fns), `cli.py`
(`--slice`, `--limit`, `--weaken`, `--csv`), `report.py`. Runner + aggregation unit-tested
with fakes; real Bedrock only in the eval job. `scripts/eval.sh` is the entrypoint.

**Baseline (real Bedrock, 67 questions), recorded in `MODEL_CARD.md`:**

| Metric | Haiku | Sonnet 4.6 |
|---|---|---|
| in_corpus correct | 38% | 36% |
| in_corpus citation (of answered) | 100% | 100% |
| in_corpus false-refusal | 44% | 18% |
| refuse refusal rate | **100%** | — |

**Negative test (the safety proof):** `scripts/eval.sh --slice refuse --weaken` swaps a
permissive agent prompt in via `deps.agent_system_prompt` → refusal rate **collapses
100% → 24%** (13/17 answered from parametric knowledge). Flag-only; default prompt stays
strict. This proves the refusal metric actually bites.

**Key finding (see `MODEL_CARD.md` + `ARCHITECTURE.md`):** the weak in_corpus *correctness*
is **synthesis + labels, not retrieval**. Sonnet 4.6 halves false-refusal but leaves
correctness flat (~37%) — the ceiling is the **non-expert website-Q&A labels** (§19), not
model capability. **False refusal is the tolerable error** (a false grounded answer is
worse), so correctness tuning is **deferred to Step 15** (post-launch, end-to-end). Model
kept **Haiku** (Sonnet = 3× cost, no correctness gain). Retrieval threshold kept **0.45**
(measured: 0.70 would auto-refuse 92% of real questions).

**Where to verify (human):**
- `scripts/eval.sh --slice in_corpus` and `scripts/eval.sh --slice refuse` — prints the
  scored summary + failure lines.
- `scripts/eval.sh --slice refuse --weaken` — watch the refusal rate collapse (negative test).
- Baseline numbers + rationale: `docs/MODEL_CARD.md` → *Evaluation results*.

---

## Step 5 — LangGraph agent (local) ✅

**Built:** the tool-calling agent (§6) — `agent` (converse + `search_regulations`) →
`retrieve → reorder → generate → guardrail → cite`, with the `refuse` path. Typed state,
one-file-per-node pure functions, injected deps, recursion limit 8, MemorySaver locally.
Prompts are versioned files in `app/agent/prompts/`. Guardrail is a stub until Step 7.

**Verified (live, real Bedrock Haiku + Pinecone):**
- **General turn** ("what can you help with?") → `path: general` — converses, **no
  retrieval, no citation**. ✅
- **In-corpus regulatory** ("minimum capital adequacy for ADIs?") → `path: answered` —
  grounded answer **citing APS 110 ¶24/25/33** with the actual ratios (CET1 4.5% / Tier 1
  6.0% / Total 8.0%), plus the citations payload. ✅
- **Out-of-corpus regulatory** (APRA crypto-custody) → `path: refused`, the **exact
  refusal string**, no citations. ✅ (the core safety property)
- **Recursion limit** trips at a low cap (unit test). ✅
- Unit: **37 tests, 94% coverage** — all five graph paths + per-node behaviour.

**Live run caught a real bug:** the model refuses but appends an explanation, so the
original exact-match refusal check leaked an `answered` + spurious citations. Fixed to
**prefix-match**; regression test added.

**Two refusal styles (by design):** a *regulatory* question the corpus can't answer →
`refuse` → the strict `I don't have the information to answer this.` (the eval label). An
*out-of-scope* question (Companies House, US Fed CCAR, nonsense) → the agent **gently
declines**, stating it specialises in Australian APRA standards, without answering from
its own knowledge (prompt-tightened after the live run showed it giving UK registration
steps). The Step-6 refusal metric scores "declined vs answered from knowledge," not
exact-string match. See the graph diagram in `ARCHITECTURE.md`.

**Where to verify (human):** `scripts/agent.sh "<question>"` — see the `[path: …]` tag,
answer, and citations. Config: models in `.env` (`us.anthropic.claude-haiku-4-5-…`).

---

## Step 4 — Ingestion pipeline (local) ✅

**Built:** `.docx` → per-document chunk (2048/400) → Cohere/Bedrock embed → Pinecone upsert,
with a content-hash skip and versioned namespace. Typed config in `core/config.py`; CLI at
`scripts/ingest.sh`. Chunk metadata carries the **real chunk text** (fixes the notebook's
placeholder) + `doc_id` + `chunk_index` + `standard_id` + title.

**Verified (live):**
- Ingested **91 standards → 2,430 chunks** into Pinecone namespace `v1` (1024-dim). ✅
- **Retrieval quality:** `"capital adequacy … for ADIs"` → top-5 all **APS 110**;
  `"board responsibility for risk management framework"` → **CPS 220 / CPS 510** —
  each match carries real text + `standard_id` + title + `chunk_index`. ✅
- **No-op re-run** (the idempotency property): a second `ingest` reports
  `docs=91 ingested=0 skipped=91` — content-hash skip works. ✅
- Unit: **16 tests, 95% coverage** — including no-cross-document-contamination and the
  content-hash skip.

**Where to verify (human):**
- **Pinecone console** → index `apraqa` → namespace `v1` → **2,430 vectors, dim 1024**.
- CLI: `scripts/ingest.sh search "<query>"` returns the expected standard; run
  `scripts/ingest.sh ingest` again → `skipped=91` (no-op).

**Notes:** the corpus (`dataset/standards/`, 91 `.docx`) and `.env` are **gitignored** —
never committed. Content-hash state lives in Pinecone (chunk-0 metadata), so the no-op
survives with no local manifest. Bedrock model access is no longer request-gated.

---

## Step 3 — CI pipeline + OIDC ✅

**Built:** GitHub Actions CI on every PR — lint/type/test, dependency audit, terraform
fmt/validate/tfsec/plan — authenticating to AWS via **OIDC (no stored keys)** using the
read-only `apraqa-ci` role. Plus `scripts/tf.sh`, the backend package + test harness, and
`docs/ACCEPTED_RISKS.md`.

**Where to verify (human):**
- **GitHub → Actions** — the `CI` workflow runs on each PR; three jobs (python, security,
  terraform) go green.
- **GitHub → the PR** — a **redacted** terraform plan summary is posted as a comment
  (addresses + counts only; no account id / values).
- **GitHub → Settings → Secrets and variables → Actions** — `AWS_CI_ROLE_ARN` and
  `ALARM_EMAIL` present (values hidden).
- **IAM** → [Roles](https://us-east-1.console.aws.amazon.com/iam/home#/roles) →
  **`apraqa-ci`** → trust: GitHub OIDC for this repo; permissions: `ReadOnlyAccess` +
  budgets read. It can plan, **not** apply.

**Verified:**
- CI **green** on PR #4 across all three jobs; terraform plans **as the read-only CI role**
  via OIDC — no stored keys.
- Plan comment posted and **redacted** (0 account-id hits).
- **Negative test:** a `ruff F401` lint error turned the python job **RED** (gate blocks).
- tfsec **pinned** to v1.28.14 (deterministic, after the `tfsec-action` latest-release
  lookup proved flaky); 8 passed / 5 justified-ignored (see `ACCEPTED_RISKS.md`).

**CLI:**
```
gh pr checks <pr>                              # all pass on a clean PR
gh secret list --repo mlstudios-ai/apra-qa     # AWS_CI_ROLE_ARN, ALARM_EMAIL
```

---

## Step 2 — Budget + ECR + dev provider 🔨

**Done:**
- ✅ **ECR repo `apraqa-app`** + lifecycle policy — applied (in Terraform state). Verified:
  `IMMUTABLE` tags, `scanOnPush=true`, AES256; **ECR login succeeded** (auth + reach OK).
- ✅ `docs/ARCHITECTURE.md` decision log started; `docs/STANDARD_PRACTICES.md` created.

**Deferred:**
- ⏳ ECR **push/pull** full test — local Docker daemon wasn't running. Will confirm at
  Step 8 (image build) or when Docker Desktop is started.

**Done — provisioning role + budget** (recorded for reproduction / forks):
1. **Provisioning role bootstrapped:** admin ran `scripts/bootstrap-deployer-role.sh`,
   creating `apraqa-deployer` (`PowerUserAccess` + scoped IAM mgmt) and granting
   `aiengineer` `sts:AssumeRole`. `deployer_role_arn` set in gitignored terraform.tfvars.
   Terraform now applies **as the deployer** — verified: no AccessDenied. ✅
2. **Budget created:** `apraqa-monthly-dev` — **$30 USD MONTHLY**, project-scoped
   (`TagKeyValue: user:Project$apraqa`), notifications at **80% / 100% ACTUAL + 100%
   FORECASTED**. Idempotent (re-plan → No changes). ✅
3. **Still to do — activate the `Project` cost-allocation tag:** Billing → *Cost
   allocation tags* → activate **`Project`** so the budget attributes spend (~24h to
   populate). The budget is created and functional; the tag makes measurement work. If a
   future budget change denies, enable *"IAM user and role access to Billing"*.

**Where to verify the provisioning role (human — AWS console):**
- **IAM** → [Roles](https://us-east-1.console.aws.amazon.com/iam/home#/roles) →
  **`apraqa-deployer`** → *Permissions* shows `PowerUserAccess` + `apraqa-iam-management`;
  *Trust relationships* shows `aiengineer` may assume.

**Where to verify (human — AWS console):**
- **ECR** →
  [repositories](https://ap-southeast-2.console.aws.amazon.com/ecr/repositories?region=ap-southeast-2)
  → **`apraqa-app`** ✅
- **Billing → Cost allocation tags** →
  [tags](https://us-east-1.console.aws.amazon.com/billing/home#/preferences/tags) →
  **`Project`** = *Active*
- **Billing → Budgets** →
  [budgets](https://us-east-1.console.aws.amazon.com/billing/home#/budgets) →
  **`apraqa-monthly-dev`** (after re-apply) — $30, project-scoped, email alerts.

**CLI:**
```
aws ecr describe-repositories --repository-names apraqa-app --region ap-southeast-2   # ✅
# after re-apply (resource-scoped view works with the singular call):
aws budgets describe-budget --account-id <account-id> --budget-name apraqa-monthly-dev
```

**Addendum (post-deploy, user-found):** capability answers ("what do you cover?") listed
topics from model knowledge, not the index. Fixed: `scripts/corpus-manifest.py` generates
`prompts/corpus.md` (89 standards) with the ingestion extractor; loader substitutes at
`{{corpus}}`; prompt forbids claiming coverage beyond it. Surfaced two real bugs: the
extractor missed all 51 **Reporting Standards** (no citation metadata since Step 4 —
regex widened, `--force` re-ingest repaired the index, ~$0.35), and `delete_doc` broke
on current pinecone SDK `ListItem` pages (coerced; regression test). Live-verified: the
deployed capability answer's 15 claimed standards all present in the manifest. Adds
~1.2k tokens to the Haiku routing hop (~$0.002/turn).
