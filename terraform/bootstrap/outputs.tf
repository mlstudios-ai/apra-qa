output "state_bucket_name" {
  description = "S3 bucket holding remote Terraform state (consumed by env backend.hcl)."
  value       = aws_s3_bucket.state.id
}

output "lock_table_name" {
  description = "DynamoDB table used for state locking."
  value       = aws_dynamodb_table.lock.name
}

output "region" {
  description = "Region of the state backend."
  value       = var.aws_region
}
