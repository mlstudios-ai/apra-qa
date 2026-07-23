# API Lambda — FastAPI via Lambda Web Adapter, container image, streaming (CLAUDE.md §5).
#
# - Image referenced BY DIGEST (never a mutable tag): the digest is an input variable set
#   by the deploy flow after `scripts/build-push.sh`; the committed default is a
#   placeholder so `terraform plan` works before any image exists (apply would fail — by
#   design, deploys must supply a real digest).
# - `publish = true` + the `live` alias: rollback = point the alias at the previous
#   immutable version (§15). The Function URL and CloudFront target the alias.
# - reserved_concurrency caps parallel model spend (§13) — deliberately tight (2) while
#   the endpoint is public-without-quota between Steps 10 and 11 (ACCEPTED_RISKS.md).

locals {
  # sha256 of the empty string — syntactically valid, guaranteed-nonexistent placeholder.
  placeholder_digest = "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  api_image          = "${data.aws_ecr_repository.app.repository_url}@${coalesce(var.api_image_digest, local.placeholder_digest)}"
}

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
      BEDROCK_GUARDRAIL_ID            = aws_bedrock_guardrail.this.guardrail_id
      BEDROCK_GUARDRAIL_VERSION       = aws_bedrock_guardrail_version.this.version
      BEDROCK_INPUT_GUARDRAIL_ID      = aws_bedrock_guardrail.input.guardrail_id
      BEDROCK_INPUT_GUARDRAIL_VERSION = aws_bedrock_guardrail_version.input.version
      DDB_CHECKPOINTER_TABLE          = aws_dynamodb_table.checkpointer.name
      SECRETS_MANAGER_SECRET_ID       = aws_secretsmanager_secret.app.id
      # Explicit: the deployed Lambda has no .env; a wrong default here cost a debug
      # cycle (app crashed on startup with the config-default index name).
      PINECONE_INDEX_NAME  = var.pinecone_index_name
      PINECONE_NAMESPACE   = var.pinecone_namespace
      LANGFUSE_ENVIRONMENT = var.environment
      LOG_LEVEL            = "INFO"
      # Auth + quotas (§12, §13). The demo password is NOT here — Secrets Manager only.
      COGNITO_USER_POOL_ID       = aws_cognito_user_pool.app.id
      COGNITO_CLIENT_ID          = aws_cognito_user_pool_client.app.id
      DDB_QUOTA_TABLE            = aws_dynamodb_table.quota.name
      DDB_AUDIT_TABLE            = aws_dynamodb_table.audit.name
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

# Only CloudFront (via OAC, SigV4) may invoke the Function URL. TWO grants required —
# the AWS docs' example gives both, and empirically the URL returns 403 with only
# InvokeFunctionUrl (found live at Step 10; RESPONSE_STREAM invokes need InvokeFunction).
resource "aws_lambda_permission" "cloudfront_invoke_url" {
  statement_id           = "AllowCloudFrontOAC"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.api.function_name
  qualifier              = aws_lambda_alias.live.name
  principal              = "cloudfront.amazonaws.com"
  source_arn             = aws_cloudfront_distribution.app.arn
  function_url_auth_type = "AWS_IAM"
}

resource "aws_lambda_permission" "cloudfront_invoke_function" {
  statement_id  = "AllowCloudFrontInvokeFunction"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  qualifier     = aws_lambda_alias.live.name
  principal     = "cloudfront.amazonaws.com"
  source_arn    = aws_cloudfront_distribution.app.arn
}
