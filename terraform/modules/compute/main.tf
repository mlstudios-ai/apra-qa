# API Lambda — FastAPI via Lambda Web Adapter, container image, streaming (CLAUDE.md §5).
# Includes the runtime IAM role (the function's execution identity — folded in here rather
# than a separate module, so the role's log-group reference stays internal), the runtime
# secret container, log group, immutable-version alias, and the IAM-auth Function URL.
#
# - Image referenced BY DIGEST (never a mutable tag): the digest is an input set by the
#   deploy flow after scripts/build-push.sh; the committed default is a placeholder so
#   `terraform plan` works before any image exists (apply would fail — by design).
# - `publish = true` + the `live` alias: rollback = point the alias at the previous
#   immutable version (§15). The Function URL and CloudFront target the alias.
# - The two CloudFront->Lambda invoke permissions live in modules/edge (the downstream
#   consumer), not here, to keep the module dependency one-directional.

locals {
  # sha256 of the empty string — syntactically valid, guaranteed-nonexistent placeholder.
  placeholder_digest = "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  api_image          = "${var.ecr_repository_url}@${coalesce(var.api_image_digest, local.placeholder_digest)}"
}

# --- runtime secret ----------------------------------------------------------------------
# Secrets Manager (§2.8) — the ONLY store for runtime secrets (Pinecone + Langfuse keys).
# Terraform creates the container; the VALUES are set out-of-band by scripts/put-secrets.sh
# so they never enter Terraform state or the repo. The Lambda reads them at cold start via
# SECRETS_MANAGER_SECRET_ID (core/config.py overlay).
#
# AWS-managed key: the secret's confidentiality rests on IAM (only the API Lambda role may
# read it); a CMK adds $1/mo + rotation surface without changing that boundary.
#tfsec:ignore:aws-ssm-secret-use-customer-key
resource "aws_secretsmanager_secret" "app" {
  name        = "${var.name_prefix}-${var.environment}-app"
  description = "APRA-QA runtime secrets: pinecone_api_key, langfuse_public_key, langfuse_secret_key. Values managed by scripts/put-secrets.sh, never by Terraform."

  recovery_window_in_days = var.secret_recovery_window_days
}

# --- runtime IAM role --------------------------------------------------------------------
# Least privilege the request path actually uses (CLAUDE.md §22: any broader policy flagged).
# Provisioning identity is separate (scripts/iam/); this role is what the code runs as.

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "api_lambda" {
  name               = "${var.name_prefix}-${var.environment}-api-lambda"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "api_lambda" {
  # Structured logs to this function's own log group only. The ":*" spans that group's
  # streams — the narrowest CloudWatch Logs grammar allows; not an account-wide wildcard.
  #tfsec:ignore:aws-iam-no-policy-wildcards
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.api.arn}:*"]
  }

  # Model invocation: exactly the model families the app calls (Claude via the au.
  # inference profile — which fans out to regional foundation models, hence the region
  # wildcard on foundation-model ARNs; that breadth is required by how profiles work).
  #tfsec:ignore:aws-iam-no-policy-wildcards
  statement {
    sid = "BedrockInvoke"
    actions = [
      "bedrock:InvokeModel",
      "bedrock:InvokeModelWithResponseStream",
    ]
    resources = [
      "arn:aws:bedrock:${var.aws_region}:${var.account_id}:inference-profile/au.anthropic.*",
      "arn:aws:bedrock:*::foundation-model/anthropic.*",
      "arn:aws:bedrock:${var.aws_region}::foundation-model/cohere.embed-english-v3",
    ]
  }

  # Health probe (§16): /api/health pings Bedrock with ListFoundationModels. Control-plane
  # read-only; the action does not support resource scoping, hence the one "*" here —
  # flagged per §22, accepted as it grants only model-catalogue listing.
  #tfsec:ignore:aws-iam-no-policy-wildcards
  statement {
    sid       = "BedrockHealth"
    actions   = ["bedrock:ListFoundationModels"]
    resources = ["*"]
  }

  # The independent grounding check (§10) — these guardrails only.
  statement {
    sid       = "Guardrail"
    actions   = ["bedrock:ApplyGuardrail"]
    resources = [var.guardrail_arn, var.input_guardrail_arn]
  }

  # Conversation state — the checkpointer table only.
  statement {
    sid = "Checkpoints"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:Query",
      "dynamodb:BatchWriteItem",
    ]
    resources = [var.checkpointer_arn]
  }

  # Quota + spend counters: read/create/atomic-update. Audit: append-only (PutItem —
  # the runtime can write records but never read or alter the trail).
  statement {
    sid       = "Quota"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [var.quota_arn]
  }

  statement {
    sid       = "AuditAppend"
    actions   = ["dynamodb:PutItem"]
    resources = [var.audit_arn]
  }

  # Session exchange (§12): the ONE admin auth call, on this pool only.
  statement {
    sid       = "CognitoSessionExchange"
    actions   = ["cognito-idp:AdminInitiateAuth"]
    resources = [var.cognito_user_pool_arn]
  }

  # Runtime secrets — this one secret, read-only.
  statement {
    sid       = "Secrets"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.app.arn]
  }
}

resource "aws_iam_role_policy" "api_lambda" {
  name   = "runtime"
  role   = aws_iam_role.api_lambda.id
  policy = data.aws_iam_policy_document.api_lambda.json
}

# --- lambda ------------------------------------------------------------------------------

# Logs carry no PII by design (§16 — correlation IDs, not question text); AWS-managed
# encryption at rest suffices without a CMK.
#tfsec:ignore:aws-cloudwatch-log-group-customer-key
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${var.name_prefix}-${var.environment}-api"
  retention_in_days = 30
}

# X-Ray tracing off: request tracing is Langfuse's job here (§7 — span per node, tokens,
# cost); X-Ray would duplicate it at extra per-trace cost with less domain signal.
#tfsec:ignore:aws-lambda-enable-tracing
resource "aws_lambda_function" "api" {
  function_name = "${var.name_prefix}-${var.environment}-api"
  role          = aws_iam_role.api_lambda.arn
  package_type  = "Image"
  image_uri     = local.api_image
  publish       = true

  architectures = ["arm64"] # matches the image build; ~20% cheaper per GB-s than x86_64
  memory_size   = 1024      # LangGraph + clients need headroom; CPU scales with memory
  timeout       = 120       # a full regulatory turn streams well within this; hard stop after

  reserved_concurrent_executions = var.api_reserved_concurrency

  environment {
    # Non-secret configuration only (§2.8) — secrets come from Secrets Manager at runtime.
    variables = {
      APP_ENV                         = var.environment
      AWS_LWA_INVOKE_MODE             = "response_stream"
      BEDROCK_REGION                  = var.aws_region
      BEDROCK_GUARDRAIL_ID            = var.guardrail_id
      BEDROCK_GUARDRAIL_VERSION       = var.guardrail_version
      BEDROCK_INPUT_GUARDRAIL_ID      = var.input_guardrail_id
      BEDROCK_INPUT_GUARDRAIL_VERSION = var.input_guardrail_version
      DDB_CHECKPOINTER_TABLE          = var.checkpointer_table
      SECRETS_MANAGER_SECRET_ID       = aws_secretsmanager_secret.app.id
      # Explicit: the deployed Lambda has no .env; a wrong default here cost a debug
      # cycle (app crashed on startup with the config-default index name).
      PINECONE_INDEX_NAME  = var.pinecone_index_name
      PINECONE_NAMESPACE   = var.pinecone_namespace
      LANGFUSE_ENVIRONMENT = var.environment
      LOG_LEVEL            = "INFO"
      # Auth + quotas (§12, §13). The demo password is NOT here — Secrets Manager only.
      COGNITO_USER_POOL_ID       = var.cognito_user_pool_id
      COGNITO_CLIENT_ID          = var.cognito_client_id
      DDB_QUOTA_TABLE            = var.quota_table
      DDB_AUDIT_TABLE            = var.audit_table
      GLOBAL_DAILY_SPEND_CAP_USD = var.global_daily_spend_cap_usd
    }
  }

  depends_on = [aws_cloudwatch_log_group.api]
}

# Immutable-version alias: `live` is what the URL serves; rollback moves this pointer.
resource "aws_lambda_alias" "live" {
  name             = "live"
  function_name    = aws_lambda_function.api.function_name
  function_version = aws_lambda_function.api.version

  lifecycle {
    # The rollback drill (and a real rollback) repoints this out-of-band; Terraform must
    # not "correct" it back to the latest version on an unrelated apply.
    ignore_changes = [function_version]
  }
}

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  qualifier          = aws_lambda_alias.live.name
  authorization_type = "AWS_IAM"         # §5: never NONE — an open URL is unmetered model spend
  invoke_mode        = "RESPONSE_STREAM" # §5: streaming through LWA
}
