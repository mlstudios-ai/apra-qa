# terraform/envs/dev

Dev environment root config. Separate state from `prod`.

Populated from PLAN.md Step 1 onward:
`backend.tf`, `budget.tf`, `ecr.tf`, `lambda.tf`, `cloudfront.tf`, `dns.tf`,
`cognito.tf`, `bedrock.tf`, `dynamodb.tf`, `iam.tf`, plus `variables.tf` and a
`terraform.tfvars.example` (real `terraform.tfvars` is gitignored).
