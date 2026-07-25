variable "name_prefix" {
  description = "Prefix for all resource names (e.g. apraqa)."
  type        = string
}

variable "environment" {
  description = "Environment name (dev/prod)."
  type        = string
}

variable "account_id" {
  description = "AWS account id (S3 bucket-name uniqueness)."
  type        = string
}

variable "hosted_zone_name" {
  description = "Existing Route53 hosted zone (e.g. example.com). Empty = no custom domain: CloudFront serves on its default *.cloudfront.net."
  type        = string
}

variable "app_subdomain" {
  description = "Subdomain under hosted_zone_name (apraqa => apraqa.example.com). Ignored when hosted_zone_name is empty."
  type        = string
}

variable "function_url" {
  description = "The API Lambda Function URL (from modules/compute) used as the /api origin."
  type        = string
}

variable "function_name" {
  description = "API Lambda function name (for the CloudFront invoke permissions)."
  type        = string
}

variable "alias_name" {
  description = "API Lambda `live` alias name (qualifier on the invoke permissions)."
  type        = string
}
