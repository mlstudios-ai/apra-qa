# scripts/iam — provisioning identity bootstrap

One-time IAM setup, run by an **admin** via `scripts/bootstrap-deployer-role.sh`. This
is a deliberate bootstrap exception (like the state backend): you can't Terraform your
way into the permissions Terraform needs. Policy templates use `${ACCOUNT_ID}` /
`${DEV_USER}` placeholders, substituted at run time so no account ID is committed.

## Identity model (provisioning vs runtime)

| Identity | Kind | Permissions | Created by |
|---|---|---|---|
| dev user (`aiengineer`) | human | only `sts:AssumeRole` on the deployer (+ its dev-group baseline) | pre-existing |
| `<prefix>-deployer` | **provisioning** role | `PowerUserAccess` + scoped IAM mgmt | **this bootstrap (admin)** |
| `<prefix>-ci-deploy` | provisioning role | scoped to `deploy.yml` | Terraform (Step 3) |
| `<prefix>-api` / `<prefix>-ingestion` | **runtime** roles | least-privilege to Bedrock/DynamoDB/S3/Secrets | Terraform (Step 10) |

All names derive from `NAME_PREFIX` (default `apraqa`), which must match Terraform's
`var.name_prefix`. The role is named `<prefix>-deployer` (tool-agnostic — usable for
Terraform, CloudFormation, CDK, etc.), not tied to any one IaC tool.

Provisioning power and runtime power are never the same identity.

## Files

- **`deployer-trust-policy.json`** — who may assume the deployer role (the dev user).
- **`deployer-iam-management-policy.json`** — the IAM powers `PowerUserAccess` omits, so
  the deployer can create this project's runtime/CI roles + the GitHub OIDC provider.
  WRITE actions are scoped to `apraqa-*` (least privilege); a few LIST actions can't be
  resource-scoped by AWS and are read-only on `*`.
- **`aiengineer-assume-deployer-policy.json`** — grants the dev user `sts:AssumeRole` on
  the deployer. The dev user's only elevated standing privilege.

## After running the script

Put the printed ARN in `terraform/envs/dev/terraform.tfvars` (gitignored):

```
deployer_role_arn = "arn:aws:iam::<account-id>:role/apraqa-deployer"
```

Terraform's AWS provider then assumes the role automatically. Hardening options (not
enabled by default, to keep frequent Terraform runs frictionless): add an MFA condition
(`aws:MultiFactorAuthPresent`) or an `ExternalId` to the trust policy.
