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
| 2 | Budget + ECR + dev provider | 🔨 in progress (awaiting apply approval) | — |
| 3 | CI pipeline + OIDC | ⬜ not started | — |
| 4 | Ingestion pipeline (local) | ⬜ not started | — |
| 5 | LangGraph agent (local) | ⬜ not started | — |
| 6 | Eval harness + baseline | ⬜ not started | — |
| 7 | Bedrock Guardrail | ⬜ not started | — |
| 8 | Langfuse tracing | ⬜ not started | — |
| 9 | FastAPI + Dockerfile (LWA) | ⬜ not started | — |
| 10 | Deploy to dev (edge + compute) | ⬜ not started | — |
| 11 | Cognito + session + quotas + cap | ⬜ not started | — |
| 12 | Eval gate + promote to prod | ⬜ not started | — |
| 13 | Alarms, dashboard, runbook, DR | ⬜ not started | — |
| 14 | Next.js frontend | ⬜ not started | — |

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

## Step 2 — Budget + ECR + dev provider 🔨

**Building:** $30/mo AWS Budget with email alerts; ECR repo for the shared app image;
`docs/ARCHITECTURE.md` decision log started. **Apply pending your approval** — this
section gets the evidence + console locations once applied.

**Where to verify (human — AWS console), once applied:**
- **Billing → Budgets** →
  [budgets](https://us-east-1.console.aws.amazon.com/billing/home#/budgets) →
  **`apraqa-monthly-dev`** ($30, alerts at 80%/100% actual + 100% forecast to
  `<alarm-email>`). *(Budgets live in the global Billing console.)*
- **ECR** →
  [repositories](https://ap-southeast-2.console.aws.amazon.com/ecr/repositories?region=ap-southeast-2)
  → **`apraqa-app`** (immutable tags, scan-on-push).

**CLI (once applied):**
```
aws budgets describe-budgets --account-id <account-id> \
  --query 'Budgets[?BudgetName==`apraqa-monthly-dev`]'
aws ecr describe-repositories --repository-names apraqa-app --region ap-southeast-2
```

_Evidence to be filled in after apply._
