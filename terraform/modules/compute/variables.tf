# The API Lambda is the integration hub — it wires together every other module's outputs,
# hence the large input surface. All ARNs/ids/names come in as variables (a module never
# references sibling modules directly; the env root does the wiring).

variable "name_prefix" {
  description = "Prefix for all resource names (e.g. apraqa)."
  type        = string
}

variable "environment" {
  description = "Environment name (dev/prod)."
  type        = string
}

variable "aws_region" {
  description = "Region the Lambda runs in (also BEDROCK_REGION and the model-ARN region)."
  type        = string
}

variable "account_id" {
  description = "AWS account id (for scoping the Bedrock model/inference-profile ARNs)."
  type        = string
}

# --- image -------------------------------------------------------------------------------

variable "ecr_repository_url" {
  description = "ECR repository URL for the app image (from terraform/global)."
  type        = string
}

variable "api_image_digest" {
  description = "sha256 digest of the API image. Empty uses a placeholder so plan works pre-image; apply requires the real digest."
  type        = string
  default     = ""
}

variable "api_reserved_concurrency" {
  description = "Reserved concurrency for the API Lambda (user-capacity knob, not the spend cap)."
  type        = number
}

variable "secret_recovery_window_days" {
  description = "Secrets Manager recovery window (days). 0 allows immediate delete/recreate (dev); prod may set 30."
  type        = number
  default     = 0
}

# --- guardrails (from modules/guardrails) ------------------------------------------------

variable "guardrail_id" { type = string }
variable "guardrail_version" { type = string }
variable "guardrail_arn" { type = string }
variable "input_guardrail_id" { type = string }
variable "input_guardrail_version" { type = string }
variable "input_guardrail_arn" { type = string }

# --- data tables (from modules/data) -----------------------------------------------------

variable "checkpointer_table" { type = string }
variable "checkpointer_arn" { type = string }
variable "quota_table" { type = string }
variable "quota_arn" { type = string }
variable "audit_table" { type = string }
variable "audit_arn" { type = string }

# --- auth (from modules/auth) ------------------------------------------------------------

variable "cognito_user_pool_id" { type = string }
variable "cognito_user_pool_arn" { type = string }
variable "cognito_client_id" { type = string }

# --- non-secret runtime config -----------------------------------------------------------

variable "pinecone_index_name" { type = string }
variable "pinecone_namespace" { type = string }
variable "global_daily_spend_cap_usd" { type = number }
