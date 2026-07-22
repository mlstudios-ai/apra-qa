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
| 2 | Budget + ECR + provisioning role | 🔨 ECR applied; needs admin to bootstrap the deployer role, then budget | — |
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

**Done:**
- ✅ **ECR repo `apraqa-app`** + lifecycle policy — applied (in Terraform state). Verified:
  `IMMUTABLE` tags, `scanOnPush=true`, AES256; **ECR login succeeded** (auth + reach OK).
- ✅ `docs/ARCHITECTURE.md` decision log started; `docs/STANDARD_PRACTICES.md` created.

**Deferred:**
- ⏳ ECR **push/pull** full test — local Docker daemon wasn't running. Will confirm at
  Step 8 (image build) or when Docker Desktop is started.

**Blocked (budget) — needs the provisioning-role bootstrap, then re-apply.** Rather than
grant the dev user piecemeal billing perms, we established the standard identity model
(see `scripts/iam/README.md`, `ARCHITECTURE.md`). One-time admin action unblocks the
budget *and* every later step:

1. **Create the provisioning role (as admin, dev account):**
   ```
   AWS_PROFILE=<admin> scripts/bootstrap-deployer-role.sh
   ```
   Creates `apraqa-deployer` (`PowerUserAccess` — includes `budgets:*` — plus scoped IAM
   mgmt) and grants `aiengineer` `sts:AssumeRole`. Put the printed ARN in the gitignored
   `terraform/envs/dev/terraform.tfvars`:
   ```
   deployer_role_arn = "arn:aws:iam::<account-id>:role/apraqa-deployer"
   ```
   Terraform then assumes the role automatically.
2. **Activate the `Project` cost-allocation tag:** Billing → *Cost allocation tags* →
   activate **`Project`** (appears ~24h after tagged resources exist). Makes the
   project-scoped budget (`user:Project$apraqa`) actually measure spend. If budget apply
   still denies, enable *"IAM user and role access to Billing"* in Account settings.

After #1, re-run `terraform -chdir=terraform/envs/dev apply` (creates just the budget).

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
