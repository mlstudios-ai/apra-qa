output "ecr_repository_url" {
  description = "ECR repository URL for the shared app image (push target for CI)."
  value       = aws_ecr_repository.app.repository_url
}

output "budget_name" {
  description = "Name of the monthly cost budget."
  value       = aws_budgets_budget.monthly.name
}

output "ci_role_arn" {
  description = "ARN of the GitHub Actions CI role (set as the AWS_CI_ROLE_ARN repo secret)."
  value       = aws_iam_role.ci.arn
}

output "guardrail_id" {
  description = "Bedrock Guardrail ID (set as BEDROCK_GUARDRAIL_ID for the app)."
  value       = aws_bedrock_guardrail.this.guardrail_id
}

output "guardrail_version" {
  description = "Published Bedrock Guardrail version the app references (BEDROCK_GUARDRAIL_VERSION)."
  value       = aws_bedrock_guardrail_version.this.version
}
