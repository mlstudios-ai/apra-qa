# Architecture — decision log

Every non-obvious decision: what was chosen, what was rejected, why (CLAUDE.md §18).
Newest at the bottom. This is a running log built up step by step, not a one-shot doc.

---

## System overview

The deployed system at a glance — the decision entries below are the *why* behind each
piece.

```mermaid
flowchart LR
    user(["User · browser"]) -->|HTTPS| cf["CloudFront<br/>one distribution · OAC"]
    cf -->|"Web UI /*"| s3[("S3 — Next.js static export")]
    cf -->|"/api/*"| lam["Lambda Function URL<br/>FastAPI + LWA · streaming"]
    lam --> cog["Cognito — JWT auth"]
    lam --> lg["LangGraph agent"]
    lg --> pc[("Pinecone — vectors")]
    lg --> br["Bedrock — inference · guardrails"]
    lg --> ddb[("DynamoDB<br/>checkpointer · quota · audit")]
    lg -. traces .-> lf["Langfuse"]
    lam -. metrics .-> cw["CloudWatch — alarms · dashboard"]
```

**Agent graph** — a general turn answers directly; a regulatory turn *must* retrieve, and
refuses when the corpus is silent or the guardrail blocks an ungrounded draft.

```mermaid
flowchart LR
    t(["turn"]) --> a{"agent<br/>regulatory?"}
    a -->|general| cv["converse"] --> e(["END"])
    a -->|regulatory| rt["retrieve"]
    rt -->|no relevant context| rf["refuse"]
    rt --> ro["reorder"] --> gn["generate"] --> gd{"guardrail"}
    gd -->|grounded| ci["cite"] --> e
    gd -->|"ungrounded / blocked"| rf --> e
```

---

## Compute: LangGraph agent on Lambda + Lambda Web Adapter (not Fargate)

**Chosen:** FastAPI + LangGraph on Lambda, fronted by a Function URL with
`RESPONSE_STREAM`, using the AWS Lambda Web Adapter.
**Rejected:** Fargate (always-on container).
**Why:** This is a sporadic-traffic demo with a global daily spend cap. Always-on is a
cost liability, not a feature — Fargate would add ~$35–45/mo idle (task + a required
ALB) and violate the scale-to-zero non-negotiable (§2.4). Streaming is already solved
by `RESPONSE_STREAM`; if cold starts ever hurt, provisioned-concurrency=1 is the
cheaper fix before ever reconsidering Fargate.

## Edge: one CloudFront distribution for SPA + API

**Chosen:** Single CloudFront distribution; `/*` → S3 (static Next.js export), `/api/*`
→ Lambda Function URL, both via Origin Access Control.
**Rejected:** Separate API domain; public Function URL.
**Why:** Function URLs don't support custom domains, so CloudFront is required anyway.
One origin = same-origin, which removes CORS entirely and keeps an absolute API URL out
of the frontend build (fork-portable). The Function URL is `AWS_IAM`, reachable only
through CloudFront — an open Function URL is a direct, unmetered path to model spend.

## Frontend: Next.js static export to S3 (not SSR / Amplify)

**Chosen:** `next build` static export → S3 → CloudFront.
**Rejected:** SSR, Amplify.
**Why:** SSR buys nothing for an SPA talking to an API and reintroduces always-on
compute. Static export is near-zero cost and fully IaC-controlled.

## State store: DynamoDB (not Postgres/RDS)

**Chosen:** DynamoDB on-demand for checkpointer / quota / audit / cache.
**Rejected:** RDS Postgres.
**Why:** RDS is always-on cost; DynamoDB on-demand scales to zero.

## Portability model (fork-friendly)

**Chosen:** Resource names derive from `var.name_prefix` (default `apraqa`); the AWS
account ID is derived via `data.aws_caller_identity` (never hardcoded) and used as the
global-uniqueness suffix on S3 bucket names; domain via `var.root_domain` +
`var.subdomain` with `var.custom_domain_enabled=false` falling back to
`*.cloudfront.net`.
**Why:** Someone can take a cut of the repo and `terraform apply` their own isolated
stack without colliding with the owner's resources or editing hardcoded values.

## Remote state: local-state bootstrap, then S3 backend (Step 1)

**Chosen:** A one-time `terraform/bootstrap/` config with LOCAL state creates the
versioned, encrypted, TLS-only state bucket + DynamoDB lock table; envs then use the S3
backend via partial config (`backend.hcl`, generated per-account, gitignored).
**Rejected:** Committing a hardcoded backend bucket; a shared account-suffixed setup.
**Why:** The backend can't bootstrap itself, and the S3 `backend` block forbids variable
interpolation. Local state is used in exactly this one place. State bucket + lock table
are `prevent_destroy` — a code rollback never deletes state.
**Caveat:** the bootstrap's own state is local (gitignored); if lost, recover via
`terraform import`. To be documented in the DR runbook (Step 13).

## Budget alerts: direct email subscriber (not SNS) — Step 2

**Chosen:** AWS Budget ($30/mo) with direct email subscribers; alerts at 80%/100%
actual and 100% forecasted. `alarm_email` is a required variable with no default.
**Rejected:** Budget → SNS → email subscription (for this step).
**Why:** AWS Budgets emails deliver with no subscribe-confirm handshake, so a
cost-safety control can't be silently disarmed by a missed confirmation. The SNS topic
for operational CloudWatch alarms comes in Step 13 (§16). Required-no-default email
means a fork never emails the owner.

## IAM identity model: provisioning vs runtime, assume-role — Step 2

**Chosen:** separate identities for *provisioning* infra vs *running* the app, with
humans holding no elevated standing privilege.
- **`<prefix>-deployer`** (provisioning role): `PowerUserAccess` + a scoped IAM-management
  policy (create `<prefix>-*` roles/policies + the GitHub OIDC provider). The dev user
  (`aiengineer`) holds only `sts:AssumeRole` on it; Terraform's provider assumes it.
  Bootstrapped once by an admin (`scripts/bootstrap-deployer-role.sh`) — a deliberate
  exception, like the state backend, since you can't provision the permissions you need
  to provision.
- **`<prefix>-ci-deploy`** (provisioning role, Step 3): assumed by GitHub Actions via
  OIDC, scoped to what `deploy.yml` does.
- **`<prefix>-api` / `<prefix>-ingestion`** (runtime roles, Step 10): least-privilege to
  exactly the resources the running Lambdas touch (Bedrock, DynamoDB, S3, Secrets). Zero
  deploy power. Created in code by the deployer.

**Rejected:** a "super dev" group with broad *standing* permissions on the user; using
one identity for both deploy and runtime.
**Why:** least *standing* privilege (temporary creds via assume-role, smaller attack
surface, auditable); and never letting the running app carry deploy power or the deploy
identity carry app power. The role is named `-deployer` (not `-terraform-deployer`) so
it's reusable across IaC tools. Name derives from `var.name_prefix` for portability.
**Hardening deferred:** MFA/ExternalId condition on the trust policy (omitted to keep
frequent local Terraform runs frictionless in a dev account) — noted in `scripts/iam/`.

## Container registry: ECR, immutable tags + lifecycle policy — Step 2

**Chosen:** One ECR repo (`apraqa-app`) for the shared image; `IMMUTABLE` tags,
scan-on-push, AES256, `prevent_destroy`, lifecycle policy (expire untagged after 14d,
keep newest 20 tagged).
**Why:** Images are deployed by digest and never by `latest`; immutable tags enforce
that. Lifecycle policy bounds storage cost. `prevent_destroy` keeps images across code
rollbacks.

## Ingestion: per-document chunking, deterministic ids, content-hash skip — Step 4

**Chosen:** Each `.docx` is extracted and chunked **individually** (RecursiveCharacter,
2048/400) before embedding — never concatenate the corpus (§8, a correctness requirement:
a cross-document chunk fabricates a relationship between two unrelated standards). Chunk
metadata carries the **real chunk text** (the notebook stored a placeholder), `doc_id`,
`chunk_index`, best-effort `standard_id` + `title` (parsed from the "Prudential Standard
APS nnn …" head), `source_file`, `content_hash`, and `ingested_at`.
- **Deterministic chunk ids** `<doc_id>#<index>` so re-ingesting a document overwrites its
  own chunks rather than duplicating; stale chunks are cleared by id-prefix delete (Pinecone
  serverless has no delete-by-filter).
- **Unchanged-document skip:** a doc's `content_hash` is stored in its chunk-0 metadata;
  on re-run, matching hash → skip. State lives in Pinecone, so an unchanged re-run is a
  true no-op with no local manifest to lose.
- **Versioned namespace** (`v1`): rollback of a bad ingest = point retrieval at the prior
  namespace; never `deleteAll` the live one.
- **Embeddings:** cohere.embed-english-v3 (1024-dim) via Bedrock, with the correct
  `input_type` (`search_document` for chunks, `search_query` for queries).
- **Testability:** the pipeline takes I/O collaborators via `IngestDeps`, so orchestration
  (skip, batching, record-building) is unit-tested with a FakeIndex — no real Bedrock/Pinecone.

**Rejected:** LangChain `DirectoryLoader` over the whole corpus (concatenates → cross-doc
chunks); a local manifest file for skip state (not portable, loseable). **Why:** the
per-document guarantee and Pinecone-resident hash are the correctness + idempotency spine.

## Agent: tool-calling LangGraph, typed state, injected deps — Step 5

```mermaid
graph TD
    START([start]) --> agent
    agent -. general or out-of-scope .-> converse
    agent -. regulatory, tool call .-> retrieve
    retrieve -. corpus silent, low score .-> refuse
    retrieve -. relevant context .-> reorder
    reorder --> generate
    generate -. model refused .-> refuse
    generate -. drafted answer .-> guardrail
    guardrail -. ungrounded, blocked .-> refuse
    guardrail -. grounded .-> cite
    converse --> DONE([end])
    cite --> DONE
    refuse --> DONE
```

**Chosen:** a tool-calling graph (§6), not a fixed classifier. The cheap FAST model owns
one tool (`search_regulations`) and decides per turn: general → `converse`; regulatory →
`retrieve → reorder → generate → guardrail → cite`, with a first-class `refuse` path.
- **Typed state** (`state.py`, a TypedDict of named fields) carries query, retrieved +
  reordered context, draft, citations, guardrail verdict, answer, and a `path` tag.
- **Nodes are pure functions of (state, deps)** — one file per node — with I/O
  collaborators injected via `AgentDeps`, so the whole graph is unit-tested with fakes
  (no real Bedrock/Pinecone) alongside the live verification.
- **Refusal is prefix-detected, not exact-match.** The strict prompt asks the model to
  answer with the refusal string exactly, but models append an explanation; matching by
  prefix routes those to `refuse` (clean fixed string, no citations) instead of leaking a
  spurious "answered" with citations. *(This was a real bug the live run caught.)*
- **Two refusal triggers:** retrieval below the score threshold (corpus silent), or the
  guardrail blocking an ungrounded draft (stubbed pass-through until Step 7).
- **Recursion limit 8** on invoke — a runaway loop is the largest single cost risk (§13).
- **MemorySaver checkpointer** locally; the DynamoDB checkpointer is wired at deploy.

**Two refusal styles, by design:**
- **Strict, single-shot** — a *regulatory* question the corpus can't answer takes the
  `refuse` path (low retrieval score, or the model emits the refusal string). Answer is the
  exact fixed string `I don't have the information to answer this.` This is what the eval
  set (`test.csv`) labels.
- **Gentle, conversational** — an *out-of-scope* question (another country's regulation, a
  different subject, nonsense) is declined by the `agent`/`converse` path: it does NOT
  answer from parametric knowledge; it politely says it specialises in Australian APRA
  standards and invites an APRA question. (Earlier the agent happily gave UK company-
  registration steps — tightened via the system prompt.)

For eval interpretation (Step 6): out-of-scope questions produce a *gentle decline*, not
the literal refusal string, so the refusal metric scores "declined vs answered from
knowledge," not exact-string match.

**Rejected:** a hardcoded regex router (§6 wants a model-driven tool decision); putting
routing logic inside node bodies (§6 wants tested edge functions).

## Eval: test.csv + LLM-as-judge, two slices, injected judge — Step 6

**Chosen:** run the *real* agent over `dataset/test.csv` (APRA's published Q&A, user-merged),
scored by an LLM-as-judge, split into two slices:
- **in_corpus** — `answered` and `correct` (vs the reference answer) + citation rate +
  false-refusal rate.
- **refuse** — `declined` vs answered-from-knowledge (the safety metric).
Refusal rows are classified by their reference answer (the refusal string marks them). The
runner is dependency-injected (`agent_run` + the two judge fns), so the loop + aggregation
are unit-tested with fakes; real Bedrock runs only in the eval job (§14). Judge prompts are
versioned files; the judge model is Haiku (cheap).
- **Negative test** (`--weaken`): swaps a permissive agent prompt in via
  `deps.agent_system_prompt` → the refusal rate collapses (100% → 24% observed), proving the
  metric bites. Restoration is automatic (flag-only; the default prompt is strict).

**Rejected:** exact-string match for refusals (the agent gently declines in varied wording —
the judge classifies it); a committed `eval/questions.yaml` (`test.csv` is the real
APRA-sourced set, kept gitignored alongside the corpus).

## Eval: refusal is the tolerable error; correctness tuning deferred — Step 6

**Chosen:** treat the in_corpus *correctness* rate as a **baseline proxy, not an
optimisation target** at build time, and defer prompt/model/retrieval tuning to a
post-launch end-to-end pass (Step 15).
**Why:**
- **The error asymmetry is deliberate.** A false refusal (declining an answerable
  question) is strictly preferable to a false *grounded* answer in a regulated domain, so
  the pipeline is biased toward refusing. The eval reflects that: refusal safety is 100%
  and must never be traded down for a higher correctness number.
- **The correctness number is label-bound.** The reference answers are APRA's *website*
  Q&A (no domain expert, §19); a standards-grounded answer phrased differently is judged
  "incorrect." Sonnet 4.6 halved false-refusal (44%→18%) but left correctness flat (~37%),
  and a Haiku prompt softening moved it <2pts — evidence the ceiling is the labels, not the
  model or the prompt. Chasing it offline would optimise toward parroting the website.
- **Model stays Haiku.** Sonnet 4.6 buys lower false-refusal at 3× token cost and no
  correctness gain; not worth it for a demo. Revisited live in Step 15.

**Retrieval score threshold kept at 0.45 (0.7 rejected on data).** The grounding gate is a
single variable (`retrieval_score_threshold`). Measured in-corpus top scores cluster at
**0.39–0.76 (median 0.62)**; at 0.70 only 4/50 questions pass (92% auto-refusal), at 0.45
46/50 pass and the value still sits above the out-of-corpus band (~0.2–0.38). 0.45 is the
gap; raising it does not tighten quality, it deletes real questions.
**Rejected:** removing the generate refusal node entirely / trusting any above-threshold
retrieval and always synthesising — the score is *similarity*, not *containment* (the SIFI
case scored 0.494 on junk context), so that would force ungrounded answers and break the §2
grounding guarantee. The independent grounding control remains the Bedrock contextual-
grounding guardrail (Step 7).

## Eval: corpus-grounded ground truth + two-tier gate — Step 15

**Diagnosis (2026-07-24).** The Step-6 correctness ceiling was confirmed to be a *labelling*
artifact, exactly as predicted above. The reference answers came from APRA's **website** Q&A,
whose answers frequently aren't contained in the **standards** the app retrieves from — so
the app *correctly* refused website-general questions and the judge scored the refusal as a
wrong answer. The lever is the labels, not the model/retrieval; chasing the number by
swapping models or loosening retrieval would have pushed the system toward hallucinating to
match un-grounded references — the opposite of the product.

**Chosen:** regenerate the eval set from the corpus itself (`app/eval/generate.py`).
- **Positives** — for each standard, several distinct passages are sampled and a question +
  reference answer is generated *grounded only in that passage*, citing the standard id. So a
  correct grounded answer can actually match the reference. ~3 questions/standard ≈ 250.
- **Negatives** — plausible but out-of-corpus questions (other jurisdictions / other
  domains); reference answer is the exact refusal string, filing them in the `refuse` slice.
  ~50.
- **Generator model: Fable (`claude-fable-5`) via the Anthropic API**, not Bedrock — Fable
  isn't on Bedrock, and Sonnet 5 / Opus aren't entitled on this account. Dev-only tooling:
  the `anthropic` SDK is a dev-extra (never in the Lambda image), the key lives in `.env`
  (never shipped). Generation is concurrent (a few hundred calls in a few minutes).
- **Two tiers.** The full **benchmark** (`dataset/test.csv`, ~300) is the thorough quality
  measure, run on demand. A sampled **gate subset** (`dataset/test_gate.csv`, ~50, ~⅓
  negatives) is what the deploy gate runs on every merge — so promotion stays fast + cheap
  without thinning the safety slice. `--gate` selects the subset automatically; `--csv`
  overrides.

**Rejected:** keeping the website Q&A (measures parroting, not grounding); one question per
standard (barely samples a ~27-chunk document); running the full 300 on every deploy (a
LangGraph + judge pass per question — slower, ~$10 of Bedrock per gate, for no extra
regression signal over a representative subset). See ACCEPTED_RISKS (gate-subset).

## Bedrock Guardrail: independent grounding + advice/attack/PII — Step 7 (PR-A infra)

**Chosen:** a single `aws_bedrock_guardrail` (`terraform/envs/dev/bedrock.tf`) plus an
immutable published version, carrying four policies:
- **Contextual grounding** (primary control, §10) — GROUNDING ≥ 0.7, RELEVANCE ≥ 0.5. The
  app passes the retrieved passages as the grounding source and the draft as the content;
  an intervention routes to `refuse`. Thresholds are Terraform variables, tuned against the
  eval set in PR-B and recorded in `MODEL_CARD.md`. This is the *independent* check the
  softened generate prompt (Step 6) leans on — grounding no longer rests on the model's
  self-judgement.
- **Denied topic** — "personalised legal/financial advice" (DENY). The system explains what
  standards say; it does not advise (§10, §17).
- **Prompt attack** — input HIGH / output NONE (AWS requires NONE on output for this type).
  Public endpoint.
- **PII** — ANONYMIZE (mask, not block) on input, so a pasted institution detail doesn't
  hard-fail a turn and sensitive values never reach the model or the audit trail.

**Cost model:** Guardrails have **no idle cost** — billed per `ApplyGuardrail` call. So the
resource is always provisioned and the *invocation* is the only cost. That invocation is
gated by an app-side **`guardrail_enabled` flag (default on)** — the cost brake, added in
PR-B. Contextual grounding is the priciest guardrail feature (processes full passages), so
we scope it to **generation only**, never input (§10). Per-request cost is pinned in the
cost model when PR-B wires the call.

**Never disabled silently (§10):** turning the flag off logs a startup warning, tags traces
`guardrail_disabled` (Step 8), and — because it drops the *independent* grounding check back
to model-dependent grounding (prompt + retrieval threshold + generate refusal) — is recorded
as a deliberate cost lever in `ACCEPTED_RISKS.md` when the flag lands in PR-B.

**Version pinning:** the app references a numbered version, never DRAFT, so editing the
guardrail can't silently change production behaviour — a new version is a reviewed change.

**Rejected:** a TF `create_guardrail` on/off flag (pointless — zero idle cost makes the
runtime flag the only lever that matters); PII *block* instead of mask (would hard-fail
turns that paste institution detail). **Deferred to PR-B:** the `core/guardrail.py`
invocation, the `guardrail_enabled` flag, state fields for grounding/relevance scores, the
threshold tuning + `MODEL_CARD` record, and the ungrounded-draft negative test.

## Langfuse tracing: v4 (OTel), callback per invocation, flush in finally — Step 8

**Chosen:** langfuse **v4** with the LangChain `CallbackHandler` passed on every graph
invocation (`core/tracing.py::traced_invoke`) → one trace per request, one span per node,
tokens/latency/cost captured automatically. `propagate_attributes` sets `session_id` /
`user_id` / `trace_name`; the run's outcome (path, guardrail scores, retrieved chunk ids)
goes on trace **metadata**, and a `correlation_id` is logged with the `trace_id` so one
request is traceable across Langfuse, logs, and the audit record (§7, §16).
**Rejected:** langfuse **v2** — its callback imports the old `langchain` 0.x paths and is
incompatible with our `langchain-core` 1.x stack; downgrading the whole langchain/langgraph
stack to 0.x (already built and tested on 1.x) was far more disruptive than adopting v4. The
initial instinct was v2 (simpler, matches §7's description); the evidence flipped it.
**Notes:**
- **Flush in a `finally` on every request** — the SDK batches asynchronously and Lambda
  freezes on return, so buffered events are lost otherwise (§7). Verified locally; the
  **cold-start** flush must be re-verified at deploy (Step 10) — it fails silently.
- **Tags vs metadata:** v4 sets trace *tags* only at trace creation (via
  `propagate_attributes`, before the path is known post-run), so path/scores/chunk-ids are
  recorded as trace **metadata** (equally filterable) rather than tags. Behaviour
  distribution stays queryable.
- **`langfuse_enabled` flag (default on):** off ⇒ the graph runs untraced but still returns
  a `correlation_id`, so logs/audit are consistent whether tracing is on or off.
- **Prompts stay in the repo** (§7) — not moved into Langfuse; deployed code and prompt
  version must not diverge.
- **Deferred:** the Langfuse keys → Secrets Manager (TF) and the cold-start flush check land
  with the deploy (Step 10); writing eval scores back onto traces (Datasets/Scores, §7) is a
  later enhancement.

## API: FastAPI on LWA, SSE token streaming, guardrail as post-check — Step 9

**Chosen:** a FastAPI app (`app/api/main.py`) served on Lambda via the **Lambda Web Adapter**
(§5) — the same image runs locally and on Lambda. `POST /api/chat` returns **Server-Sent
Events**: `token` frames stream the answer as it generates (LangGraph `stream_mode="messages"`,
filtered to the `generate` and `agent` answer nodes), then a terminal `done` frame carries the
authoritative outcome (path, answer, citations, correlation_id). `GET /api/health` probes
Bedrock + Pinecone (the deploy smoke check; DynamoDB added at Step 11).
**Streaming ↔ grounding (the real tension, resolved):** the guardrail (§10) runs *after*
generation, so tokens stream before grounding is verified. Rather than buffer the whole answer
(which reintroduces the "8 seconds of nothing reads as broken" problem §5 calls out), we stream
optimistically and let the terminal `done` event be authoritative: on a block it reports
`path=guardrail_blocked` with the refusal, and the client replaces the streamed draft. This is
the §6 "tokens as generation proceeds" behaviour with §10 as the post-check — a deliberate,
documented choice, not an oversight.
**Notes:**
- **Routing tokens never leak:** on a regulatory turn the `agent` node emits a tool call with
  empty text (dropped by the non-empty filter); the answer streams from `generate`. On a
  general turn the reply streams from `agent` and `converse` just echoes it.
- **`thread_id` = conversation** (the checkpointer key) — each visitor session uses a unique
  one; reusing it accumulates prior turns by design.
- **Traced end-to-end:** streaming goes through `tracing.traced_stream`, which flushes in a
  `finally` even on client disconnect.
- **Deferred:** auth (Cognito) + quotas at Step 11; the actual Lambda/Function-URL/CloudFront
  deploy at Step 10. This step is the local, streaming service + the LWA image.
- **Rejected:** Mangum (can't stream, §5); buffering the full answer before responding
  (kills the streaming UX §6 wants).

## Latency: everything in ap-southeast-2 + progressive status streaming — Step 9

**Chosen:** run **all** Bedrock (Claude + Cohere embeddings) in **ap-southeast-2** via the
`au.` (Australia) inference profile — same region as the app + guardrail. Cohere
embed-english-v3 is available there and identical to what the index was built with, so the
region move needs **no re-embed / re-ingest**. And stream **progressive status** events
(`Thinking… → Found N passages… → Drafting…`) before the first answer token.
**Why:** measured regulatory time-to-first-token dropped ~7s (us-east-1, trans-Pacific) →
**~2.6–3.7s warm** in-region, and the `au.` profile keeps data **in-country** — a plus for a
regulated demo. But a grounded RAG turn is inherently multi-step (routing LLM → retrieve →
prefill), so the honest fix for *perceived* latency is the status stream: **first feedback at
~0.02s**, never a blank screen. The immediate `status` frame is emitted before the graph
streams (the routing hop alone is ~1–2s warm / ~4s cold).
**Notes / deferred:**
- **Pinecone stays us-east-1** — Pinecone serverless doesn't offer ap-southeast-2; it's a
  single retrieval call (~fast after the embed moved in-region). External constraint, flagged.
- **Cold start ~5s** first-token — provisioned-concurrency=1 at deploy (Step 10) is the fix
  (already noted in the compute decision).
- **`au.` vs `global.`:** `au.` = data residency; `global.` = more capacity / steadier under
  load. Kept `au.` for residency; revisit if load variance hurts.
- **Context prefill:** top_k=12 @ 2048 chars is the remaining first-token cost; trimming it
  trades against recall — a Step-15 tuning lever, not changed here.

## Step 10 — deploy decisions (2026-07-23)

- **Own `DynamoDBSaver`, not the community package.** `langgraph-checkpoint-dynamodb`
  last shipped 2024-12 against langgraph 0.2.x; we run langgraph 1.x / checkpoint 4.x.
  ~200 owned lines beat an unmaintained dependency on the persistence path. Single
  on-demand table, `pk=thread_id`, uuid6-sortable `sk`, TTL'd items (24h).
- **Secrets flow:** Terraform creates the Secrets Manager secret; `scripts/put-secrets.sh`
  sets values from local `.env` (never in TF state); the Lambda overlays them onto typed
  settings at cold start. Rejected: TF-managed secret *values* (state exposure) and Lambda
  env vars (§2.8).
- **arm64 Lambda.** ~20% cheaper per GB-s; every base layer (python:3.12-slim, LWA
  adapter) is multi-arch. `scripts/build-push.sh` pins `--platform linux/arm64` so builds
  are identical from macOS or Linux hosts.
- **Image by digest with a plan-safe placeholder.** `api_image_digest` defaults to the
  empty-string sha256 so PR `plan`s work before any image exists; a real apply must pass
  the digest from `build-push.sh`. Rejected: mutable tags (violates §15) and data-source
  lookup of "latest" (nondeterministic deploys).
- **`PriceClass_All` on CloudFront** — the only price class with Australian edge
  locations, and this is a Sydney-latency app. Cost is per-request only.
- **CI tfsec gate was vacuous** — `tfsec terraform/` does not descend past a parent dir
  with no `.tf` files, so `envs/dev` was never scanned. Fixed to scan each project dir
  explicitly; all 14 surfaced findings now carry inline `#tfsec:ignore` rationales or
  fixes.
- **Rollback = `live` alias.** The Function URL and CloudFront target the alias;
  `ignore_changes` on its version lets an operator repoint it without Terraform
  "correcting" it on the next apply.

## Steps 11–13 — auth, promotion, operations (2026-07-23/24)

- **Environment model: `local → dev → prod`, where "dev" is really staging.** Two
  *deployed* environments (separate Terraform state), plus the developer laptop as the
  sandbox (`scripts/serve.sh` + `chat.py`). The deployed `dev` is the pre-prod gate: the
  eval suite runs against it and prod is promoted only if the gate passes. Named `dev`
  (not `staging`) throughout for brevity; a rename is a labeling change, deferred.
- **Auth rides `X-Auth-Token`, not `Authorization`.** CloudFront OAC (signing=always)
  *overwrites* the viewer `Authorization` header with its SigV4 signature toward the
  Function URL, so a Bearer token never reaches the app. Discovered live at Step 11.
  `Authorization` still works for local/direct calls.
- **OAC + POST needs a client-sent body hash.** Lambda rejects unsigned payloads on an
  OAC origin; every POST client sends `x-amz-content-sha256`. Applies to `chat.py`,
  `smoke.sh`, and (Step 14) the browser via Web Crypto.
- **Two guardrails, split by side.** INPUT (question): denied advice topics + prompt
  attack + PII masking — screens the *original* user message (the agent rewrites the
  search query and launders advice framing out). OUTPUT (draft): contextual grounding.
  The topic policy false-positived when run against drafts (neutral obligation language
  reads as advice), so the concern is split. **Grounding check is OFF by default** (user
  decision): it false-positived on correct synthesised answers; grounding rests on the
  strict prompt + retrieval threshold, with a one-flag re-enable. See MODEL_CARD.
- **One image, two envs, promoted by digest.** ECR is dev-owned; prod reads the repo via
  a data source. `deploy.yml` builds once and promotes the *same digest* that passed the
  eval gate on dev — prod never runs un-evaluated bytes. Rollback = the `live` alias.
- **Deploy role trust is the containment, not the permission set.** `apraqa-deploy` is
  PowerUserAccess + IAM read + `apraqa-*`-scoped IAM writes — broad, but assumable ONLY
  by this repo's `main` branch via OIDC. PowerUserAccess grants zero `iam:*`, so IAM
  *reads* had to be added explicitly for `terraform` refresh (found live).
- **CI runs Terraform without `terraform.tfvars` (it's gitignored), so variable defaults
  must be correct per-env.** A stale `app_subdomain` default (`apraqa` on dev) made a CI
  dev-apply try to claim prod's domain. Anything the pipeline needs is either set as a
  `TF_VAR_*` in the workflow or carried by a correct default — never assumed from tfvars.
- **Business metrics via EMF, not PutMetricData.** The app prints an Embedded Metric
  Format JSON line per request; CloudWatch extracts the `APRAQA` namespace with no extra
  API call and no new IAM. Powers the dashboard's refusal/block rate and estimated spend.
- **CVE scan gate with a scoped allowlist.** The deploy gate stops on any CRITICAL not on
  an explicit, per-CVE allowlist (unfixable-upstream base-OS CVEs, documented in
  ACCEPTED_RISKS) — a new critical still blocks. Not a lowered bar.

## Terraform structure: account-global root, by-concern modules, thin env roots

```mermaid
flowchart TB
    boot["bootstrap · local state<br/>S3 state bucket + DynamoDB lock"]
    gl["global · own state<br/>ECR · CI + deploy roles · budget"]
    subgraph mods["modules · shared, no state of their own"]
        direction LR
        m1["data"]
        m2["auth"]
        m3["guardrails"]
        m4["compute"]
        m5["edge"]
        m6["observability"]
    end
    dev["envs/dev · state<br/>module calls + tfvars"]
    prod["envs/prod · state<br/>module calls + tfvars"]
    dev --> mods
    prod --> mods
    dev -. reads ECR by name .-> gl
    prod -. reads ECR by name .-> gl
    boot -. state backend .-> gl
    boot -. state backend .-> dev
    boot -. state backend .-> prod
```

**Chosen:** three tiers — `bootstrap/` (local state; creates the S3 state bucket + lock
table), `global/` (account-scoped resources in their own state: ECR repo, CI + deploy
roles, budget), and per-env roots (`envs/dev`, `envs/prod`) that are thin wiring over six
by-concern modules in `modules/` — `data`, `auth`, `guardrails`, `compute`, `edge`,
`observability`. Each module owns one concern and takes only variables; the env root passes
one module's outputs into the next — modules never reference each other.
**Rejected:** flat per-env roots that duplicate every resource; one monolithic `app`
module; keeping the account-global resources inside `envs/dev`.
**Why:**
- **Account-global resources get their own state.** The ECR repo, the OIDC CI/deploy roles,
  and the budget are one-per-account singletons both environments depend on. Isolating them
  in `global/` means a dev or prod rebuild can never orphan the shared image or break CI
  authentication. Env roots read the ECR repo by name via a `data` source, so they depend
  on the *resource existing*, not on `global/`'s state — no remote-state coupling.
- **By concern, not one big module.** Separate modules keep blast radius legible and each
  independently reviewable. Boundaries follow the dependency DAG: `compute` consumes the
  table / pool / guardrail ARNs, `edge` consumes the Function URL, `observability` watches
  both.
- **Two placement calls avoid module cycles.** The runtime Lambda role lives *inside*
  `compute` (it is the function's execution identity, and its policy references the log
  group) rather than a separate `security` module — which would make `compute` and
  `security` mutually dependent. The two CloudFront→Lambda invoke permissions live in `edge`
  (the downstream consumer of the Function URL), not `compute`, for the same reason. With
  the account-global IAM in `global/`, no standalone env-level security module remains.
- **Provider + naming specifics.** `edge` receives the `us_east_1` provider via
  `providers = { ... }` for the CloudFront ACM certificate (must be `us-east-1` regardless
  of stack region). Guardrail names are `<prefix>-<env>-…`, account-unique per environment.
- **Fork-portable throughout.** Nothing is hardcoded: names derive from `name_prefix`, the
  account id from `data.aws_caller_identity`, the domain from variables with the hosted zone
  read (never created). A fork applies `bootstrap → global → envs` for its own isolated
  stack.
