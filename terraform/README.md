# Terraform

All AWS infrastructure lives here. No console clicking — if it exists in AWS, it
exists in `terraform/` (CLAUDE.md §6).

## Layout

```
modules/        reusable components
envs/dev/       dev root config   — separate state
envs/prod/      prod root config  — separate state
```

Environments are **separate directories with separate state** (CLAUDE.md §15), never a
shared resource distinguished only by a name suffix.

## Portability (fork-friendly — see PLAN.md)

Someone can take a cut of this repo and launch their own stack without colliding with
anyone else's:

- **Names** derive from `var.name_prefix` (default `apraqa`) →
  `${name_prefix}-<component>-<env>`.
- **Account ID is never hardcoded** — derived via `data.aws_caller_identity`, so
  whoever runs `apply` gets their own account injected (used as the global-uniqueness
  suffix on S3 bucket names).
- **Domain** via `var.root_domain` + `var.subdomain`, with the hosted zone read via a
  `data` source (never created — §11). Set `var.custom_domain_enabled = false` to skip
  ACM + Route53 and serve on the default `*.cloudfront.net` — zero DNS setup.
- **State backend** bucket is bootstrapped by `scripts/bootstrap.sh` (the S3 `backend`
  block is the one place Terraform forbids variable interpolation).

## Build order

Infra is introduced in dependency order (PLAN.md): remote state → budget + ECR →
OIDC/CI → ingestion → agent → guardrail → tracing → edge/compute → Cognito → prod
→ observability. **`terraform plan` is always shown before `apply`** (CLAUDE.md §22).
