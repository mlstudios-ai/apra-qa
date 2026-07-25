output "checkpointer_name" {
  description = "Checkpointer table name (DDB_CHECKPOINTER_TABLE)."
  value       = aws_dynamodb_table.checkpointer.name
}

output "checkpointer_arn" {
  description = "Checkpointer table ARN (runtime IAM grant)."
  value       = aws_dynamodb_table.checkpointer.arn
}

output "quota_name" {
  description = "Quota table name (DDB_QUOTA_TABLE)."
  value       = aws_dynamodb_table.quota.name
}

output "quota_arn" {
  description = "Quota table ARN (runtime IAM grant)."
  value       = aws_dynamodb_table.quota.arn
}

output "audit_name" {
  description = "Audit table name (DDB_AUDIT_TABLE)."
  value       = aws_dynamodb_table.audit.name
}

output "audit_arn" {
  description = "Audit table ARN (runtime IAM grant)."
  value       = aws_dynamodb_table.audit.arn
}
