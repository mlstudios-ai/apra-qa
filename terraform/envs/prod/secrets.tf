# Secrets Manager (§2.8) — the ONLY store for runtime secrets (Pinecone + Langfuse keys).
#
# Terraform creates the container; the VALUES are set out-of-band by
# scripts/put-secrets.sh so they never enter Terraform state or the repo. The Lambda
# reads them at cold start via SECRETS_MANAGER_SECRET_ID (core/config.py overlay).

# AWS-managed key: the secret's confidentiality rests on IAM (only the API Lambda role
# may read it); a CMK adds $1/mo + rotation surface without changing that boundary.
#tfsec:ignore:aws-ssm-secret-use-customer-key
resource "aws_secretsmanager_secret" "app" {
  name        = "${var.name_prefix}-${var.environment}-app"
  description = "APRA-QA runtime secrets: pinecone_api_key, langfuse_public_key, langfuse_secret_key. Values managed by scripts/put-secrets.sh, never by Terraform."

  # Dev convenience: allow immediate delete/recreate cycles. Prod should use the default
  # 30-day recovery window.
  recovery_window_in_days = 0
}
