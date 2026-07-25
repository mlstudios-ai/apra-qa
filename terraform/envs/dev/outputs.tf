output "ecr_repository_url" {
  description = "ECR repository URL for the shared app image (owned by terraform/global; read here for convenience)."
  value       = data.aws_ecr_repository.app.repository_url
}

output "guardrail_id" {
  description = "Bedrock Guardrail ID (set as BEDROCK_GUARDRAIL_ID for the app)."
  value       = module.guardrails.guardrail_id
}

output "guardrail_version" {
  description = "Published Bedrock Guardrail version the app references (BEDROCK_GUARDRAIL_VERSION)."
  value       = module.guardrails.guardrail_version
}

output "app_url" {
  description = "Public app URL (custom domain when configured, else the CloudFront default)."
  value       = module.edge.app_url
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution id (frontend deploy: cache invalidation)."
  value       = module.edge.cloudfront_distribution_id
}

output "cloudfront_domain" {
  description = "CloudFront default domain (always valid, even with a custom domain)."
  value       = module.edge.cloudfront_domain
}

output "function_url" {
  description = "Direct Lambda Function URL — must return 403 without OAC signing (the §11 negative test)."
  value       = module.compute.function_url
}

output "api_lambda_name" {
  description = "API Lambda function name (rollback drill: repoint the live alias)."
  value       = module.compute.function_name
}

output "checkpointer_table" {
  description = "DynamoDB checkpointer table name (DDB_CHECKPOINTER_TABLE)."
  value       = module.data.checkpointer_name
}

output "app_secret_id" {
  description = "Secrets Manager secret id for runtime secrets (scripts/put-secrets.sh target)."
  value       = module.compute.secret_id
}

output "cognito_user_pool_id" {
  description = "Cognito user pool id (COGNITO_USER_POOL_ID; scripts/setup-demo-user.sh)."
  value       = module.auth.user_pool_id
}

output "cognito_client_id" {
  description = "Cognito app client id (COGNITO_CLIENT_ID)."
  value       = module.auth.client_id
}

output "web_bucket" {
  description = "S3 bucket for the static frontend (Step 14 uploads here)."
  value       = module.edge.web_bucket
}

output "input_guardrail_id" {
  description = "Input-side guardrail id (BEDROCK_INPUT_GUARDRAIL_ID)."
  value       = module.guardrails.input_guardrail_id
}

output "input_guardrail_version" {
  description = "Input-side guardrail published version (BEDROCK_INPUT_GUARDRAIL_VERSION)."
  value       = module.guardrails.input_guardrail_version
}
