# Terraform

All AWS infrastructure lives here. No console clicking — if it exists in AWS, it
exists in `terraform/` (CLAUDE.md §6).

## Layout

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

| Tier | State | Holds |
|---|---|---|
| `bootstrap/` | **local** (the one exception, §15) | The S3 state bucket + DynamoDB lock table every other root backs onto. |
| `global/` | own S3 state | Account-scoped singletons both envs depend on: ECR repo, GitHub-OIDC CI + deploy roles, the project budget. |
| `modules/` | none (reusable) | Six by-concern modules — `data` (DynamoDB), `auth` (Cognito), `guardrails` (Bedrock), `compute` (Lambda + runtime IAM role + secret), `edge` (CloudFront + ACM + Route53), `observability` (alarms + dashboard). |
| `envs/dev`, `envs/prod` | own S3 state each | Thin roots: provider/backend plumbing + `terraform.tfvars` + one `module` block per concern. No resources of their own. |

Each **module owns one concern and takes only variables**; an env root passes one module's
outputs into the next — modules never reference each other. **Account-global resources live
in `global/`, not in an env**, so a dev or prod rebuild can never orphan the shared image or
break CI auth; env roots read the ECR repo by name via a `data` source. Environments are
**separate directories with separate state** (§15), never one resource with a name suffix.
`edge` is passed the `us-east-1` provider (via `providers = {}`) for the CloudFront ACM cert.

## Portability (fork-friendly)

Someone can take a cut of this repo and launch their own stack without colliding with
anyone else's:

- **Names** derive from `var.name_prefix` (default `apraqa`) → `${name_prefix}-<component>-<env>`.
- **Account ID is never hardcoded** — derived via `data.aws_caller_identity`, so whoever
  runs `apply` gets their own account injected (the global-uniqueness suffix on S3 buckets).
- **Domain** via `var.hosted_zone_name` + `var.app_subdomain`, with the hosted zone read via
  a `data` source (never created — §11). Leave `hosted_zone_name` empty to skip ACM + Route53
  and serve on the default `*.cloudfront.net` — zero DNS setup.
- **State backend** bucket is bootstrapped by `scripts/bootstrap.sh` (the S3 `backend` block
  is the one place Terraform forbids variable interpolation); `scripts/tf.sh <root>` derives
  the backend config at run time so the account id is never committed.

## Apply order

Dependency order: `bootstrap` (state backend) → `global` (ECR the image pushes to, the CI/
deploy roles) → `envs/<env>` (the application stack). `scripts/tf.sh <bootstrap|global|dev|prod>`
wraps init + the terraform command for each root. **`terraform plan` is always shown before
`apply`** (CLAUDE.md §22).
