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

output "web_bucket" {
  description = "S3 bucket for the static frontend (Step 14 uploads here)."
  value       = aws_s3_bucket.web.id
}
