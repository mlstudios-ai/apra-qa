# Architecture — decision log

Every non-obvious decision: what was chosen, what was rejected, why (CLAUDE.md §18).
Newest at the bottom. This is a running log built up step by step, not a one-shot doc.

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

## Container registry: ECR, immutable tags + lifecycle policy — Step 2

**Chosen:** One ECR repo (`apraqa-app`) for the shared image; `IMMUTABLE` tags,
scan-on-push, AES256, `prevent_destroy`, lifecycle policy (expire untagged after 14d,
keep newest 20 tagged).
**Why:** Images are deployed by digest and never by `latest`; immutable tags enforce
that. Lifecycle policy bounds storage cost. `prevent_destroy` keeps images across code
rollbacks.
