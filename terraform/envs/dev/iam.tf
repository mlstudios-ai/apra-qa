# Runtime IAM for the API Lambda — the least privilege the request path actually uses
# (CLAUDE.md §22: any broader policy must be flagged). Provisioning identity is separate
# (scripts/iam/); this role is what the code runs as.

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
      "arn:aws:bedrock:${var.aws_region}:${data.aws_caller_identity.current.account_id}:inference-profile/au.anthropic.*",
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

  # The independent grounding check (§10) — this guardrail only.
  statement {
    sid       = "Guardrail"
    actions   = ["bedrock:ApplyGuardrail"]
    resources = [aws_bedrock_guardrail.this.guardrail_arn, aws_bedrock_guardrail.input.guardrail_arn]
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
    resources = [aws_dynamodb_table.checkpointer.arn]
  }

  # Quota + spend counters: read/create/atomic-update. Audit: append-only (PutItem —
  # the runtime can write records but never read or alter the trail).
  statement {
    sid       = "Quota"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.quota.arn]
  }

  statement {
    sid       = "AuditAppend"
    actions   = ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.audit.arn]
  }

  # Session exchange (§12): the ONE admin auth call, on this pool only.
  statement {
    sid       = "CognitoSessionExchange"
    actions   = ["cognito-idp:AdminInitiateAuth"]
    resources = [aws_cognito_user_pool.app.arn]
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
