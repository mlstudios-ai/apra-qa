output "function_name" {
  description = "API Lambda function name (permissions, monitoring, rollback drill)."
  value       = aws_lambda_function.api.function_name
}

output "alias_name" {
  description = "The `live` alias name the Function URL and CloudFront target."
  value       = aws_lambda_alias.live.name
}

output "function_url" {
  description = "Direct Lambda Function URL (CloudFront origin; must 403 without OAC signing)."
  value       = aws_lambda_function_url.api.function_url
}

output "secret_id" {
  description = "Secrets Manager secret id for runtime secrets (scripts/put-secrets.sh target)."
  value       = aws_secretsmanager_secret.app.id
}
