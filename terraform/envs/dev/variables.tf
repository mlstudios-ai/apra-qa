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

variable "github_repo" {
  description = "GitHub repo (owner/name) whose Actions workflows may assume the CI role via OIDC."
  type        = string
  default     = "mlstudios-ai/apra-qa"
}

variable "create_github_oidc_provider" {
  description = "Create the GitHub Actions OIDC provider. Default false reuses an existing one (this shared account already has it); a fork whose account lacks one sets true."
  type        = bool
  default     = false
}

variable "api_image_digest" {
  description = "sha256 digest of the API image in ECR (from scripts/build-push.sh). Empty uses a placeholder so plan works pre-image; apply requires the real digest."
  type        = string
  default     = ""

  validation {
    condition     = var.api_image_digest == "" || can(regex("^sha256:[0-9a-f]{64}$", var.api_image_digest))
    error_message = "Must be a full sha256:<64 hex> image digest (or empty for plan-only)."
  }
}

variable "api_reserved_concurrency" {
  description = "Reserved concurrency for the API Lambda. A user-capacity knob, NOT the spend cap — model spend is bounded by the global daily cap + per-session quota (both fire BEFORE the model). At 2 (pre-quota default) real reloads/users hit ReservedFunctionConcurrentInvocationLimitExceeded, and session/document calls (no model) held slots too. Raised to 10 post-launch."
  type        = number
  default     = 10
}

variable "hosted_zone_name" {
  description = "Existing Route53 public hosted zone to create records in (e.g. example.com). Looked up as a data source, never created (§11). Empty = no custom domain: CloudFront serves on its default *.cloudfront.net domain (fork-friendly)."
  type        = string
  default     = ""
}

variable "app_subdomain" {
  description = "Subdomain for the app under hosted_zone_name (apraqa => apraqa.example.com). Ignored when hosted_zone_name is empty."
  type        = string
  default     = "dev.apraqa"
}

variable "pinecone_index_name" {
  description = "Pinecone index holding the ingested corpus (Step 4)."
  type        = string
  default     = "apraqa"
}

variable "pinecone_namespace" {
  description = "Pinecone namespace within the index."
  type        = string
  default     = "v1"
}

variable "global_daily_spend_cap_usd" {
  description = "Global daily model-spend cap (§13) — requests are refused BEFORE model invocation once today's estimated spend passes this. The real protection given every visitor shares one Cognito user."
  type        = number
  default     = 5
}

variable "guardrail_grounding_threshold" {
  description = "Bedrock contextual-grounding threshold (0-1): drafts scoring below are blocked as ungrounded => refuse. Tuned against the eval set (docs/MODEL_CARD.md)."
  type        = number
  # 0.55 (was 0.7), retuned 2026-07-24: correct but synthesised/formatted answers score
  # 0.5-0.65 against long legalese sources; fabricated answers still score ~0.0 (Step 7
  # negative test), so the fabrication-catching property holds with margin.
  default = 0.55
}

variable "guardrail_relevance_threshold" {
  description = "Bedrock contextual-grounding relevance threshold (0-1): responses that do not address the query are blocked => refuse."
  type        = number
  default     = 0.5
}
