variable "name_prefix" {
  description = "Prefix for all resource names (default apraqa). Set per-fork to isolate resources."
  type        = string
  default     = "apraqa"
}

variable "aws_region" {
  description = "Primary AWS region for the application stack."
  type        = string
  default     = "ap-southeast-2"
}

variable "environment" {
  description = "Environment name; part of resource names and the remote-state key."
  type        = string
  default     = "dev"
}

variable "alarm_email" {
  description = "Email for budget/cost alerts. Required, no default — so a fork never emails someone else's address."
  type        = string
}

variable "budget_monthly_usd" {
  description = "Monthly AWS Budget limit (USD). Alerts fire at 80% and 100% actual, and 100% forecasted."
  type        = number
  default     = 30
}

variable "deployer_role_arn" {
  description = "ARN of the Terraform provisioning role to assume (created by scripts/bootstrap-deployer-role.sh). Empty = use ambient credentials (fork opt-out)."
  type        = string
  default     = ""
}
