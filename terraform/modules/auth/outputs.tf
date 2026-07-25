output "user_pool_id" {
  description = "Cognito user pool id (COGNITO_USER_POOL_ID; scripts/setup-demo-user.sh)."
  value       = aws_cognito_user_pool.app.id
}

output "user_pool_arn" {
  description = "Cognito user pool ARN (runtime IAM grant for AdminInitiateAuth)."
  value       = aws_cognito_user_pool.app.arn
}

output "client_id" {
  description = "Cognito app client id (COGNITO_CLIENT_ID)."
  value       = aws_cognito_user_pool_client.app.id
}
