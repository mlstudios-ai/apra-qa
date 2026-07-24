# Accepted risks

Deliberately not built (yet), with rationale and the trigger to revisit. Recording what
we chose **not** to do is part of the engineering (CLAUDE.md §19). Silent omission is the
thing this register exists to prevent.

## Deferred capabilities

| Deferred | Rationale | Trigger to revisit |
|---|---|---|
| AWS WAF | ~$5/mo + per-rule vs a demo budget; quotas + reserved concurrency + global daily cap cover abuse | Evidence of abuse |
| Multi-region | Single-region acceptable for a demo | Not applicable |
| Per-user accounts | Shared demo account is a deliberate UX choice | Real users |
| Blue/green deploy | Alias rollback sufficient at this scale | Real users |
| Fine-tuned embeddings | Hosted embeddings adequate; cost + time | Retrieval quality plateau |
| Human eval loop | No domain experts available | Production use |

## Security-scan deferrals (tfsec ignores)

Each carries an inline `#tfsec:ignore:` at the resource with the same rationale.

| Rule | Resource | Rationale | Trigger |
|---|---|---|---|
| AVD-AWS-0132 (S3 CMK) | state bucket | SSE-S3 (AES256) sufficient for state; CMK adds cost/rotation | CMK compliance requirement |
| AVD-AWS-0089 (S3 access logging) | state bucket | Needs a separate logs bucket (bootstrap chicken-and-egg); CloudTrail covers S3 data events | Audit requirement |
| AVD-AWS-0023 (DynamoDB CMK) | lock table | Transient lock rows; CMK unwarranted | CMK compliance requirement |
| AVD-AWS-0024 (DynamoDB SSE) | lock table | Default AWS-owned-key encryption sufficient | Compliance requirement |
| AVD-AWS-0025 (DynamoDB PITR) | lock table | Holds only transient locks; PITR pointless | If the lock table ever stores durable data (it won't) |

## Other accepted risks

- **Guardrail can be disabled via `guardrail_enabled=false` (cost lever, §10, Step 7).** The
  flag defaults **on**. When off, the app makes **no `ApplyGuardrail` calls** — grounding
  then rests on the strict prompt + retrieval threshold + the generate refusal node
  (model-dependent), **not** the independent contextual-grounding check. This weakens the §2
  grounding guarantee: a topically-similar-but-unsupported answer could pass. It is **never
  silent** — disabling logs a startup warning and (Step 8) tags traces `guardrail_disabled`.
  *Trigger to re-enable:* as soon as demo cost allows; it should be off only as an emergency
  brake, not a steady state.
- **Pinecone stays in `us-east-1`, not `ap-southeast-2` (Step 9).** Everything else runs in
  Sydney, but Pinecone serverless offers only `us-east-1` / `us-west-2` / `eu-west-1` on AWS —
  no Sydney region exists, so the vector store can't be co-located. Measured cost: **~0.44s**
  per query (trans-Pacific), a minor share of the ~3s first-token. **Residency is not a
  concern:** the corpus is public APRA standards, and user questions + answers stay in-country
  via Bedrock (`au.` profile) — only the query *embedding* touches us-east-1. *Options
  considered:* us-west-2 (~0.1s closer to Sydney, needs a re-ingest — not worth it); an
  in-AWS vector store (OpenSearch/pgvector) in ap-southeast-2 would be fully in-region but
  contradicts the Pinecone choice (§3) for a ~0.44s gain. *Trigger to revisit:* Pinecone adds
  an APAC region, or retrieval latency becomes a measured bottleneck.
- **Guardrail PII masks `NAME`/`ADDRESS` on input (Step 7).** ANONYMIZE (not block) protects
  pasted institution detail, but could occasionally mask a name inside a legitimate question.
  Tunable via the entity list in `bedrock.tf`. *Trigger:* evidence of degraded retrieval from
  over-masking.


- **CI role uses `ReadOnlyAccess` (account-wide read).** The GitHub Actions CI role can
  *read* (never mutate) any resource in the shared dev account — broad, but standard for a
  `terraform plan` role; it excludes all writes and secret VALUES. *Trigger:* tighten to a
  scoped read policy if the account holds sensitive unrelated resources.
- **tfsec, not Trivy.** tfsec is in maintenance mode (superseded by Trivy) but is what
  CLAUDE.md §15 specifies and still works. *Trigger:* migrate to `trivy config` if tfsec is
  fully retired.
- **Deployer trust policy has no MFA/ExternalId condition.** Kept frictionless for frequent
  local Terraform runs in a dev account. *Trigger:* production or shared use.
- **~~`/api/chat` public without auth/quota between Steps 10 and 11~~ — CLOSED 2026-07-23:**
  Step 11 landed same-day (Cognito JWT + session quota + global daily cap, cap-fires
  drill passed). Kept for the record; the window existed for hours, bounded by
  reserved_concurrency=2 + recursion limit + budget alarm.
- **No provisioned concurrency on the API Lambda (cold start ~5s + secret/graph init).**
  Scale-to-zero is a §2 non-negotiable and the demo tolerates a cold first request;
  provisioned concurrency would be an always-on cost. *Trigger:* demo feedback that the
  first-hit latency reads as broken (flagged as a Step 15 latency lever).
- **Deploy role = PowerUserAccess + prefix-scoped IAM mutations** (2026-07-23). A
  hand-minimal policy across the ~12 services Terraform touches is brittle to every
  stack change; containment is the OIDC trust (this repo, main branch ONLY) plus
  `apraqa-*` scoping on all IAM writes and PassRole. *Trigger:* real users/prod money —
  tighten to an explicit service list, or split plan/apply roles.
- **Dev and prod share the Pinecone index/namespace** (user decision 2026-07-23). The
  corpus is identical public data, read-only at runtime, and the eval gate then tests
  the EXACT index prod serves. Risk: a bad dev re-ingest degrades prod retrieval until
  re-run. *Trigger:* corpus divergence between envs, or write-path changes.
- **Eval gate spends ~\$0.50-1 of Bedrock per merge to main** (67 questions, agent +
  judge). Accepted as the price of §2.9 "nothing reaches production without the gate".
  *Trigger:* merge frequency makes it material — subset the gate set, keep the full
  set nightly.
- **Output-side contextual-grounding guardrail is OFF** (user decision 2026-07-24).
  It repeatedly false-positived on correct answers — synthesised/formatted drafts score
  0.5-0.65 grounding against long legalese passages, and no threshold/prompt tuning made
  it reliable without risking under-blocking. Grounding is still enforced by the strict
  generation prompt (answer only from retrieved context) + the retrieval-score threshold
  (refuse when nothing relevant is retrieved). The INPUT guardrail (PII masking,
  prompt-attack filter, denied-topic/advice screening) stays ON. The grounding resource
  stays provisioned at zero idle cost — re-enable is one flag (grounding_check_enabled).
  *Trigger to revisit:* evidence of ungrounded answers in the audit trail, or a move to
  higher-stakes use.
- **Four CRITICAL base-image CVEs allowlisted in the deploy scan gate** (reviewed
  2026-07-24): `CVE-2026-5450` (glibc), `CVE-2026-57433` / `CVE-2026-13221` /
  `CVE-2026-12087` (perl-base). All are **Essential Debian packages** in
  `python:3.12-slim` with **no upstream fix released** (an `apt-get upgrade` in the build
  pulls none). glibc can't be removed; perl-base is Essential to dpkg and is **never
  invoked by the Python/LWA runtime**. The gate (`scripts/scan-verdict.sh`) still STOPS
  the deploy on any other or new CRITICAL — this is a scoped, per-CVE suppression, not a
  lowered bar. *Trigger to revisit:* a fixed package version ships (remove the entry and
  the gate re-enforces automatically), or a reachability path to these in our runtime is
  found. The Dockerfile runs `apt-get upgrade` so anything that becomes patchable clears
  without a code change.
- **CSP allows `script-src 'self' 'unsafe-inline'`** (2026-07-24, Step 14). A Next.js
  static export injects inline hydration scripts (the RSC payload) whose content changes
  every build, so per-hash allow-listing isn't practical and the app can't run under a
  no-inline-script CSP. Scoped mitigations kept: `default-src 'self'`, `connect-src 'self'`
  (API is same-origin only), `object-src 'none'`, `base-uri 'self'`, `frame-ancestors
  'none'`, and no user-supplied HTML is injected (answers render through react-markdown).
  *Trigger to revisit:* move to a nonce-based CSP if the app gains a server runtime, or
  pin script hashes if the build output stabilises.
- **API Lambda reserved concurrency = 10** (raised from 2, 2026-07-24). At 2 (a pre-quota
  spend guard) real concurrent reloads/users hit `ReservedFunctionConcurrentInvocationLimitExceeded`
  ("Rate Exceeded") — and no-model calls (`/api/session`, `/api/document`) held slots too.
  Spend is bounded by the global daily cap ($5) + per-session quota (50), both of which fire
  *before* the model, so concurrency is a user-capacity knob, not the spend cap. *Trigger:*
  raise further if legit concurrency grows; the daily cap remains the spend ceiling.
- **Deploy gate runs a ~50-question subset, not the full ~300 benchmark** (2026-07-24,
  Step 15). The corpus-grounded set is two-tier: the full `dataset/test.csv` (~300) is the
  thorough quality measure, run on demand; the deploy gate runs a sampled, refusal-weighted
  subset (`dataset/test_gate.csv`) so promotion stays fast and cheap (the full set is a
  LangGraph + judge pass per question — ~$10 of Bedrock and several minutes on every merge,
  for no extra regression signal a representative subset doesn't give). The subset is
  regenerated with the set and preserves the safety slice (~⅓ negatives). *Trigger to
  revisit:* run the full benchmark in the gate (or nightly) if a regression slips the
  subset, or before a materially higher-stakes release.
