# APRA-QA — Reversible Build Plan

A step-by-step build plan where **every step is independently reversible and
independently verified**:

- **Code** — each step is one small PR → one revertable commit on `main`.
- **Infrastructure** — each step's resources can be removed by reverting its
  Terraform and re-applying, without destroying data.
- **Verified** — no step is "done" until it is proven working by exercising the real
  behaviour, not just by the code compiling.

This document is the plan only. No code or infrastructure is built by writing it.

---

## Reversibility principles (apply to every step)

### Code (git)

- **One PR per step.** Squash-merge so each step is a single SHA on `main`.
  Rollback = `git revert <sha>` (or revert the PR from the GitHub UI).
- **Never mix infra and app** in the same commit unless a step explicitly couples
  them. A revert should undo one concern.
- **Conventional commits**; the message states the decision, not just the change.
- **Tag each completed milestone** (`v0.1-tf-skeleton`, `v0.2-ci`, `v0.3-ingestion`,
  …) so there is always a named known-good point to return to.
- **Branch protection on `main`**: PR + green CI required. No direct pushes.

### Infrastructure (Terraform)

- **Remote state is versioned.** State lives in a versioned S3 bucket with DynamoDB
  locking, so the state file itself is recoverable to any prior version.
- **`terraform plan` before every `apply`.** From step 2 on, applies run in CI, never
  from a laptop. The plan is posted to the PR and reviewed.
- **Resources introduced in dependency order.** Reverting a step's `.tf` and
  re-applying (or `terraform destroy -target=...` in dev) removes exactly that step's
  resources.
- **Data-bearing resources are protected.** DynamoDB tables, the corpus/artifact S3
  buckets, the state bucket, and ECR carry `lifecycle { prevent_destroy = true }`.
  **Rolling back code never deletes data** — data removal is a separate, deliberate,
  reviewed act.
- **Lambda ships by image digest + version/alias.** The `prod`/`dev` alias points at
  an immutable version. Rollback = move the alias to the previous version. No rebuild,
  seconds to revert. Never reference `latest`.
- **dev and prod are separate state / separate directories.** Nothing is tested only
  in prod. A prod rollback never touches dev and vice-versa.

### Verification (Definition of Done)

**A step is not complete until it is verified working.** No step is merged on "it
compiles" or "the plan applied cleanly" alone.

- **Automated first.** Unit/integration/contract tests for the step live in the same
  PR and pass in CI. Coverage floor enforced.
- **Then exercise the real behaviour.** Drive the actual flow the step adds —
  invoke the graph, curl the endpoint, deploy and hit it — and observe the result.
  Terraform steps are verified against the live AWS resource, not just the plan.
- **Include the negative test.** For anything with a safety or failure property
  (refusal, guardrail, quota, cap, auth, eval gate), prove it *blocks/refuses* when it
  should, not only that it passes when it should. A control that has never fired is
  unverified.
- **Idempotency.** For infra, a second `apply` shows no drift; for ingestion, an
  unchanged re-run is a no-op.
- **Record the evidence.** Each PR description states what was run and what was
  observed (command + result, screenshot, or trace link). The **Verify** line in each
  step below is the minimum bar.
- **Verification is scripted, not manual.** Deploy, test, ingestion, and the
  per-step verification drills live in `scripts/` (CLAUDE.md §18) so each is
  repeatable and runs identically locally and in CI. CI and the Makefile call these
  scripts; a "Verify" step that can only be reproduced by hand does not count.

---

## Operations that are hard to reverse — always gate behind explicit confirmation

- `terraform destroy` against any data store or the state backend
- Pinecone `delete(deleteAll=...)` or dropping an index/namespace
- Deleting the `us-east-1` ACM certificate (revalidation is slow)
- Editing records in the shared `mlstudios.ai` hosted zone — we only add our own
  `apraqa.*` records and read the zone via a `data` source; we never manage the zone

---

## Steps

Each step lists: **Deliverable**, the **PR/commit boundary**, **Reverse (code)**,
**Reverse (infra)**, **Verify**, and a **Data safety** note where relevant.

### Step 0 — Repo hygiene (no infra)

- **Deliverable:** `.gitignore`, PR template, CODEOWNERS, branch protection, empty
  package skeletons (`backend/`, `frontend/`, `terraform/`) with READMEs. No cloud
  resources.
- **PR boundary:** one PR.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** n/a.
- **Verify:** open a throwaway PR and confirm it is required to merge; attempt a
  direct push to `main` and confirm it is **rejected**; skeleton packages import/build.

### Step 1 — Terraform remote-state backend (bootstrap)

- **Deliverable:** a small bootstrap config (local state, one-time) that creates the
  versioned state S3 bucket + DynamoDB lock table; then migrate to the S3 backend.
  This is the only place local state is used.
- **PR boundary:** one PR for bootstrap + backend config.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** the state bucket + lock table are `prevent_destroy`. To truly
  tear down you flip the flag and `destroy` deliberately — not something a code
  rollback can do by accident.
- **Verify:** `terraform init` migrates to the S3 backend; a state object appears in
  the bucket and shows **multiple versions** after a change; a concurrent apply is
  **blocked by the lock** (negative test); restore a prior state version from the
  bucket to prove recoverability.
- **Data safety:** bucket versioning on from creation → the state file is recoverable.

### Step 2 — Terraform skeleton: budget + ECR + dev provider

- **Deliverable:** AWS Budget with alarm (first real resource — cost cap before any
  model call), ECR repo, provider/backends for the `dev` env. `docs/ARCHITECTURE.md`
  started.
- **PR boundary:** one PR; `plan` reviewed before `apply`.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** budget + ECR are removable by reverting the `.tf`. ECR is
  `prevent_destroy` (holds images); reverting code leaves the repo, which is correct.
- **Verify:** `aws budgets describe-budgets` and `aws ecr describe-repositories`
  return the resources; push and pull a test image to ECR; a second `terraform apply`
  shows **no drift** (idempotent). Confirm the budget alarm notification target is
  subscribed.
- **Data safety:** ECR retains pushed images across code rollbacks.

### Step 3 — CI pipeline (`ci.yml`) + OIDC

- **Deliverable:** GitHub Actions CI — ruff, mypy, tests, `pip-audit`, `terraform
  fmt/validate/tfsec`, `terraform plan` posted to PRs. OIDC role for read/plan (no
  long-lived keys).
- **PR boundary:** one PR (workflow) + one TF change (OIDC role).
- **Reverse (code):** revert the workflow PR.
- **Reverse (infra):** `destroy` the OIDC role via TF revert.
- **Verify:** a clean PR goes **green** across all jobs and posts a `plan` comment;
  a PR that introduces a lint error / failing test / `tfsec` finding is **blocked**
  (negative test); confirm CI assumed the OIDC role with **no stored AWS keys** in the
  repo or secrets.

### Step 4 — Ingestion pipeline (local only, no infra)

- **Deliverable:** `ingestion/` — per-document `.docx` chunking (2048/400), Cohere
  embeddings via Bedrock, upsert to Pinecone **with actual chunk text + doc_id +
  chunk_index + standard title/clause in metadata** (fixes the notebook's placeholder
  metadata). Content-hash skip for unchanged docs. Standalone retrieval-quality check.
- **PR boundary:** one PR.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** none provisioned yet. Pinecone is external.
- **Verify:** run ingestion on the corpus; assert per-document chunk counts and that
  **no chunk spans two doc_ids** (the cross-contamination guarantee); assert retrieved
  metadata carries real text + doc_id + chunk_index; run a set of known regulatory
  queries and confirm the expected standard appears in top-k; re-run unchanged and
  confirm it is a **no-op** (content-hash skip); verify namespace switch works.
- **Data safety:** **write each ingestion run into a versioned Pinecone namespace**
  (e.g. `v1`, `v2`). Rollback of a bad ingest = point retrieval at the previous
  namespace; never `deleteAll` the live namespace. Old namespace deleted only after
  the new one is verified.

### Step 5 — LangGraph agent (local)

- **Deliverable:** tool-calling agent per CLAUDE.md §6 — `agent` (converse +
  `search_regulations` tool), `retrieve → reorder → generate → guardrail → cite`,
  `refuse` path. Typed state, recursion limit 8, pure-function nodes, unit tests.
  Guardrail node stubbed/mocked until Step 7.
- **PR boundary:** one PR (or a few, node-by-node).
- **Reverse (code):** revert the PR(s).
- **Reverse (infra):** none.
- **Verify:** per-node unit tests pass; run the compiled graph locally on three cases
  and confirm behaviour: (a) **general turn** → converses, no retrieval, no citation;
  (b) **in-corpus regulatory question** → grounded answer **with citation**;
  (c) **out-of-corpus regulatory question** → the exact **refusal string** (negative
  test — the core safety property). Force a loop and confirm the recursion limit trips.

### Step 6 — Eval harness + baseline

- **Deliverable:** eval harness over `dataset/test.csv` (APRA-sourced Q&A, gitignored
  with the corpus), split into two slices — **in_corpus** (answered/correct/citation/
  false-refusal) and **refuse** (out-of-scope safety) — scored by LLM-as-judge,
  dependency-injected runner. Baseline recorded in `docs/MODEL_CARD.md`.
- **PR boundary:** one PR.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** none.
- **Verify:** the runner produces scores across all criteria and a baseline is
  recorded; refusal cases are scored as **refusals**; deliberately weaken the strict
  prompt (`--weaken`) and confirm the refusal rate **collapses** (proves the test
  actually bites), then restore (flag-only).
- **Note:** the in_corpus *correctness* number is a **proxy bounded by non-expert
  labels** (website Q&A, no domain expert — §19) and is not an optimisation target at
  this stage. Prompt/model/retrieval tuning to raise it is **deferred to Step 15**,
  done end-to-end against the live app, not the offline judge.

### Step 7 — Bedrock Guardrail (contextual grounding)

- **Deliverable:** guardrail defined in Terraform; wired into `generate`; thresholds
  tuned against the eval set and recorded in `MODEL_CARD.md`.
- **PR boundary:** TF PR + code-wiring PR (kept separable).
- **Reverse (code):** revert the wiring PR — agent falls back to the mock/no-op node.
- **Reverse (infra):** guardrail is stateless; `destroy` via TF revert cleanly.
- **Verify:** feed a deliberately **ungrounded** draft answer and confirm the
  guardrail **blocks** it → routes to `refuse` (negative test); confirm a properly
  grounded answer **passes**; record the chosen thresholds and the pass/block examples.

### Step 8 — Langfuse tracing

- **Deliverable:** callback handler on every graph invocation, span per node,
  per-request `flush()` (verified under cold start). Langfuse keys in Secrets Manager
  (TF).
- **PR boundary:** TF (secret) PR + code PR.
- **Reverse (code):** revert the code PR — tracing is additive, agent still runs.
- **Reverse (infra):** `destroy` the secret via TF revert.
- **Verify:** after an invocation, a trace appears in Langfuse with **one span per
  node** and tokens/latency populated; force a **cold start** and confirm the trace
  still lands (the flush gotcha — the failure that is silent); confirm the correlation
  ID matches between the trace and the structured logs.

### Step 9 — FastAPI + Dockerfile (LWA), streaming local

- **Deliverable:** FastAPI app, Lambda Web Adapter Dockerfile, streaming confirmed
  locally with uvicorn. No deploy yet.
- **PR boundary:** one PR.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** none.
- **Verify:** run under uvicorn; `curl -N` the chat endpoint and observe tokens
  arriving **incrementally**, not buffered into one final chunk; `/api/health` returns
  200; run the same image locally to confirm local/deployed parity.

### Step 10 — Deploy to dev (edge + compute)

- **Deliverable:** build image → push to ECR **by digest** → Lambda + Function URL
  (`AWS_IAM`, `RESPONSE_STREAM`) + CloudFront (OAC) + ACM (us-east-1) + Route53
  `apraqa.*` records. Health endpoint smoke-tested.
- **PR boundary:** one TF PR; `plan` reviewed.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** **Lambda rollback = alias → previous version** (fast, no
  rebuild). Full teardown = `destroy` the dev edge stack. Route53: only our records
  are removed; the hosted zone (data source) is untouched. ACM cert left in place on
  code rollback to avoid slow revalidation.
- **Verify:** `GET /api/health` returns 200 over **HTTPS via the CloudFront domain**;
  streaming works **end-to-end through CloudFront** (tokens incremental); the Function
  URL is **not reachable directly** without OAC (negative test — expect 403); perform
  an **alias-rollback drill**: move the alias to a prior version and confirm the change
  takes effect, then move it back.
- **Data safety:** DNS/edge changes are reversible; no data store touched.

### Step 11 — Cognito + session endpoint + quotas + global cap

- **Deliverable:** Cognito user pool + demo user (TF), `POST /api/session`
  server-side auth exchange, session quota + global daily spend cap in DynamoDB.
  **Deliberately trigger the cap in dev to prove it fires.**
- **PR boundary:** TF PR + code PR.
- **Reverse (code):** revert the code PR — endpoints removed; agent still runnable.
- **Reverse (infra):** Cognito `destroy` via TF revert. Quota/audit tables are
  `prevent_destroy` — a code rollback leaves them intact by design.
- **Verify:** `POST /api/session` returns a JWT + session ID; an authed request
  succeeds and an **unauthed request returns 401** (negative test); the quota
  decrements and the remaining count is correct; **force the global daily cap and
  confirm "demo limit reached" is returned _before_ any model is invoked** (the
  required cost-control test); inspect the browser network traffic and confirm the
  **demo credentials never reach the client**.
- **Data safety:** rolling back auth code does not delete the audit/quota tables.

### Step 12 — Eval gate in `deploy.yml` + promote to prod

- **Deliverable:** `deploy.yml` — build/scan/push by digest → deploy dev → run eval
  → **stop if below threshold** → `terraform apply` prod (separate state) → smoke
  test → auto-rollback alias on failure.
- **PR boundary:** workflow PR + prod TF PR.
- **Reverse (code):** revert the workflow PR.
- **Reverse (infra):** prod rollback = alias → previous version. Prod state is
  separate from dev.
- **Verify:** a normal merge deploys through the gate and the prod smoke test passes;
  **force a below-threshold eval** and confirm the deploy **stops before prod**
  (negative test); **force a failing smoke test** and confirm the **auto-rollback**
  moves the alias back; confirm prod runs the image **by digest**, not `latest`.

### Step 13 — Alarms, dashboard, runbook, DR test

- **Deliverable:** CloudWatch alarms + dashboard, `docs/RUNBOOK.md`, and a **tested
  DR rebuild** (`terraform apply` + re-ingest) once in dev.
- **PR boundary:** one TF PR + docs.
- **Reverse (code):** revert the PR.
- **Reverse (infra):** observability resources `destroy` cleanly via TF revert.
- **Verify:** trip each alarm (synthetically or by breaching threshold) and confirm
  an **SNS email arrives**; confirm the dashboard populates with real metrics; **run
  the DR rebuild once** in dev — `terraform apply` from clean state plus a re-ingest —
  and confirm the rebuilt stack answers a known question correctly.

### Step 14 — Next.js frontend (last)

- **Deliverable:** Next.js static export → S3, served via CloudFront. Auto-login,
  chat, quota indicator, disclaimer. Plain is fine.
- **PR boundary:** one PR.
- **Reverse (code):** revert the PR; redeploy previous export.
- **Reverse (infra):** S3 objects are re-deployable; CloudFront invalidation on
  rollback. Bucket versioning retains prior builds.
- **Verify:** load the live site → **auto-login** reaches a working chat in one click;
  ask an in-corpus question (grounded + **cited**), an out-of-corpus question
  (**refusal**), and a general-chat turn; the **quota indicator updates** and the
  **disclaimer is visible**; roll back by redeploying the previous export and confirm
  the site reverts.

### Step 15 — Eval-quality & tuning pass (post-launch, end-to-end)

Deferred from Step 6 deliberately: prompt/model/retrieval quality is best tuned once
the app is live and can be exercised end-to-end, against real transcripts rather than an
offline proxy judge on non-expert labels.

- **Deliverable:** revisit the in_corpus correctness weakness with the levers that
  actually move it, decided from live behaviour:
  1. **Reasoning model** — the baseline showed Haiku over-refuses at synthesis
     (false-refusal 44%); Sonnet 4.6 halved it (18%) but did **not** raise correctness
     (~37%, label-bound). Decide Haiku vs Sonnet 4.6 on live answer quality + cost, not
     the offline number.
  2. **Retrieval** — hybrid search / better recall so borderline questions (score
     0.39–0.55) surface the answering passage.
  3. **Eval labels** — a small **expert-adjudicated** slice derived from the *standards*,
     not the APRA website, so correctness stops being bounded by source mismatch.
  4. **Generate prompt** — tune against real transcripts (one offline tweak moved the
     number <2pts; it needs end-to-end iteration).
- **Latency levers (⚑ flagged from Step 9 — revisit if shaving TTFT is worth it):** warm
  first-token is ~3s (Sydney). Remaining costs, cheapest-first:
  1. **Provisioned-concurrency = 1** on the API Lambda — kills the ~2s cold-start delta
     (comes at Step 10; measure the live warm/cold spread first).
  2. **Trim `top_k` / generate context** — the ~1.4s prefill is the biggest single piece;
     fewer/smaller passages to `generate` cut it, traded against recall (eval it).
  3. **Pinecone → us-west-2** — ~0.1s closer to Sydney than us-east-1, but needs a full
     re-ingest; Pinecone has **no** ap-southeast-2 region (external ceiling). Marginal —
     only if every 100ms counts. (An in-AWS vector store in Sydney would recover the full
     ~0.44s but contradicts the Pinecone choice §3.)
- **PR boundary:** iterative; each lever its own small PR.
- **Reverse (code):** revert the PR; prompts and model IDs are config/versioned files.
- **Verify:** live end-to-end runs show improved correctness **without regressing the
  refusal-safety metric** — false refusal is the *tolerable* error (a false grounded
  answer in a regulated domain is strictly worse), so no tuning may trade refusal safety
  for correctness.

---

## Quick rollback reference

| To undo… | Do this |
|---|---|
| A merged step | `git revert <sha>` → PR → CI → merge |
| A bad prod deploy | Move `prod` Lambda alias to previous version (seconds) |
| A bad infra change | Revert the TF PR → `plan` → `apply`; or `destroy -target` in dev |
| A bad ingestion | Point retrieval at the previous Pinecone namespace |
| A corrupted state file | Restore prior version from the versioned state bucket |
| Everything (rebuild) | `terraform apply` from clean state + re-ingest (DR procedure) |

Data stores (`prevent_destroy`) are never removed by a rollback — deleting data is
always a separate, explicit, reviewed action.
