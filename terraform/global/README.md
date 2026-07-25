# terraform/global

Account-scoped resources that are **not** per-environment and must outlive any single
env's teardown. Kept in their own root + state (`global/terraform.tfstate`) so a dev or
prod rebuild can never break CI auth or orphan the shared image.

| Resource | Why it's global |
|---|---|
| ECR repository (`<prefix>-app`) + lifecycle policy | One image serves both envs; the digest that passes the eval gate on dev is what deploys to prod (§15). |
| Monthly budget (`<prefix>-monthly`) | A single project-wide cost cap tracking `Project=<prefix>` spend across all envs (§13). |
| GitHub OIDC CI role + deploy role (+ policies) | Account-global identities assumed by CI/CD (§7, §15). The OIDC provider itself is referenced as a data source unless `create_github_oidc_provider = true`. |

Env roots (`envs/dev`, `envs/prod`) consume the ECR repo via their own
`data "aws_ecr_repository"` lookup (by name), so they do **not** depend on this root's
state — only on the resources existing.

## Usage

```sh
scripts/tf.sh global init
scripts/tf.sh global plan
scripts/tf.sh global apply
```

Apply this root **before** dev/prod on a full rebuild (it owns the OIDC/deploy roles CI
needs and the ECR image the env Lambdas reference).
