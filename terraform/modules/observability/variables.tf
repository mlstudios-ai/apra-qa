variable "name_prefix" {
  description = "Prefix for all resource names (e.g. apraqa)."
  type        = string
}

variable "environment" {
  description = "Environment name (dev/prod); part of alarm/dashboard names and the EMF dimension."
  type        = string
}

variable "aws_region" {
  description = "Region for dashboard widgets."
  type        = string
}

variable "alarm_email" {
  description = "Email subscribed to the SNS alarm topic."
  type        = string
}

variable "global_daily_spend_cap_usd" {
  description = "Daily spend cap (§13); the spend-near-cap alarm fires at 80% of this."
  type        = number
}

variable "function_name" {
  description = "API Lambda function name (Lambda alarms + dashboard, from modules/compute)."
  type        = string
}

variable "checkpointer_table" {
  description = "Checkpointer table name (DynamoDB throttle alarm, from modules/data)."
  type        = string
}

variable "quota_table" {
  description = "Quota table name (DynamoDB throttle alarm, from modules/data)."
  type        = string
}

variable "audit_table" {
  description = "Audit table name (DynamoDB throttle alarm, from modules/data)."
  type        = string
}
