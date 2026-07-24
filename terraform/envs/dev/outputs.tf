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

output "app_url" {
  description = "Public app URL (custom domain when configured, else the CloudFront default)."
  value       = local.use_domain ? "https://${local.app_fqdn}" : "https://${aws_cloudfront_distribution.app.domain_name}"
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution id (frontend deploy: cache invalidation)."
  value       = aws_cloudfront_distribution.app.id
}

output "cloudfront_domain" {
  description = "CloudFront default domain (always valid, even with a custom domain)."
  value       = aws_cloudfront_distribution.app.domain_name
}

output "function_url" {
  description = "Direct Lambda Function URL — must return 403 without OAC signing (the §11 negative test)."
  value       = aws_lambda_function_url.api.function_url
}

output "api_lambda_name" {
  description = "API Lambda function name (rollback drill: repoint the live alias)."
  value       = aws_lambda_function.api.function_name
}

output "checkpointer_table" {
  description = "DynamoDB checkpointer table name (DDB_CHECKPOINTER_TABLE)."
  value       = aws_dynamodb_table.checkpointer.name
}

output "app_secret_id" {
  description = "Secrets Manager secret id for runtime secrets (scripts/put-secrets.sh target)."
  value       = aws_secretsmanager_secret.app.id
}

output "cognito_user_pool_id" {
  description = "Cognito user pool id (COGNITO_USER_POOL_ID; scripts/setup-demo-user.sh)."
  value       = aws_cognito_user_pool.app.id
}

output "cognito_client_id" {
  description = "Cognito app client id (COGNITO_CLIENT_ID)."
  value       = aws_cognito_user_pool_client.app.id
}

output "web_bucket" {
  description = "S3 bucket for the static frontend (Step 14 uploads here)."
  value       = aws_s3_bucket.web.id
}

output "input_guardrail_id" {
  description = "Input-side guardrail id (BEDROCK_INPUT_GUARDRAIL_ID)."
  value       = aws_bedrock_guardrail.input.guardrail_id
}

output "input_guardrail_version" {
  description = "Input-side guardrail published version (BEDROCK_INPUT_GUARDRAIL_VERSION)."
  value       = aws_bedrock_guardrail_version.input.version
}
