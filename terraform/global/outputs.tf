output "ecr_repository_url" {
  description = "ECR repository URL for the shared app image (push target for CI/deploy)."
  value       = aws_ecr_repository.app.repository_url
}

output "ecr_repository_arn" {
  description = "ECR repository ARN."
  value       = aws_ecr_repository.app.arn
}

output "budget_name" {
  description = "Name of the monthly cost budget."
  value       = aws_budgets_budget.monthly.name
}

output "ci_role_arn" {
  description = "GitHub Actions CI role (set as the AWS_CI_ROLE_ARN repo secret)."
  value       = aws_iam_role.ci.arn
}

output "deploy_role_arn" {
  description = "GitHub Actions deploy role (set as the AWS_DEPLOY_ROLE_ARN repo secret)."
  value       = aws_iam_role.deploy.arn
}
