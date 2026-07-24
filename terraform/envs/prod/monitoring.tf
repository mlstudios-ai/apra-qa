# Observability (CLAUDE.md §16) — SNS-email alarms + a CloudWatch dashboard.
#
# Native Lambda/DynamoDB metrics power the operational alarms; the app's EMF metrics
# (namespace APRAQA — core/metrics.py) power the business panels (refusal rate, guardrail
# block rate, estimated spend). Each alarm's meaning / diagnosis / fix lives in RUNBOOK.md.

# AWS-managed SNS key (free): alarm notifications carry only alarm names + states — no PII
# or secrets — so a customer-managed key is cost/complexity without benefit here.
#tfsec:ignore:aws-sns-topic-encryption-use-cmk
resource "aws_sns_topic" "alarms" {
  name              = "${var.name_prefix}-${var.environment}-alarms"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_sns_topic_subscription" "alarms_email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

locals {
  fn         = aws_lambda_function.api.function_name
  alarm_dims = { FunctionName = local.fn }
}

# --- Lambda health -------------------------------------------------------------------

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "${var.name_prefix}-${var.environment}-lambda-errors"
  alarm_description   = "API Lambda error count over 5 min. Runbook: RUNBOOK.md#lambda-errors."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = local.alarm_dims
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 3
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
  ok_actions          = [aws_sns_topic.alarms.arn]
}

resource "aws_cloudwatch_metric_alarm" "lambda_p99_latency" {
  alarm_name          = "${var.name_prefix}-${var.environment}-lambda-p99-latency"
  alarm_description   = "API Lambda p99 duration (ms) — a cold start or slow model. RUNBOOK.md#latency."
  namespace           = "AWS/Lambda"
  metric_name         = "Duration"
  dimensions          = local.alarm_dims
  extended_statistic  = "p99"
  period              = 300
  evaluation_periods  = 2
  threshold           = 30000 # 30s p99 — well above the ~3-8s warm path, catches degradation
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
}

resource "aws_cloudwatch_metric_alarm" "lambda_throttles" {
  alarm_name          = "${var.name_prefix}-${var.environment}-lambda-throttles"
  alarm_description   = "API Lambda throttles — reserved concurrency exhausted (abuse or a spike). RUNBOOK.md#throttles."
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = local.alarm_dims
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 5
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
}

# --- DynamoDB throttling (checkpointer + quota + audit) ------------------------------

resource "aws_cloudwatch_metric_alarm" "ddb_throttles" {
  for_each = {
    checkpoints = aws_dynamodb_table.checkpointer.name
    quota       = aws_dynamodb_table.quota.name
    audit       = aws_dynamodb_table.audit.name
  }
  alarm_name          = "${var.name_prefix}-${var.environment}-ddb-throttle-${each.key}"
  alarm_description   = "DynamoDB throttled requests on ${each.value}. RUNBOOK.md#dynamodb-throttling."
  namespace           = "AWS/DynamoDB"
  metric_name         = "ThrottledRequests"
  dimensions          = { TableName = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
}

# --- Business: spend approaching the daily cap (§13) ---------------------------------
# Sum of the app's EstimatedCostUSD over 24h; warns at 80% of the cap before the hard
# stop refuses users. treat_missing_data=notBreaching so a quiet day never false-alarms.

resource "aws_cloudwatch_metric_alarm" "spend_near_cap" {
  alarm_name          = "${var.name_prefix}-${var.environment}-spend-near-cap"
  alarm_description   = "Estimated daily model spend passed 80% of the cap. RUNBOOK.md#spend-cap."
  namespace           = "APRAQA"
  metric_name         = "EstimatedCostUSD"
  dimensions          = { Environment = var.environment }
  statistic           = "Sum"
  period              = 86400
  evaluation_periods  = 1
  threshold           = var.global_daily_spend_cap_usd * 0.8
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]
}

# --- Business: guardrail-block-rate anomaly (§16) ------------------------------------
# A spike in guardrail_blocked means retrieval degraded or someone is probing. Metric
# math: blocked / total over 15 min, alarm when > 40% on non-trivial volume.

resource "aws_cloudwatch_metric_alarm" "guardrail_block_rate" {
  alarm_name          = "${var.name_prefix}-${var.environment}-guardrail-block-rate"
  alarm_description   = "Guardrail/refusal block rate spike — retrieval degraded or probing. RUNBOOK.md#block-rate."
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  threshold           = 0.4
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  metric_query {
    id          = "rate"
    expression  = "IF(total > 5, blocked / total, 0)"
    label       = "guardrail_blocked_rate"
    return_data = true
  }
  metric_query {
    id = "blocked"
    metric {
      namespace   = "APRAQA"
      metric_name = "RequestCount"
      dimensions  = { Environment = var.environment, Path = "guardrail_blocked" }
      period      = 900
      stat        = "Sum"
    }
  }
  metric_query {
    id = "total"
    metric {
      namespace   = "APRAQA"
      metric_name = "RequestCount"
      dimensions  = { Environment = var.environment }
      period      = 900
      stat        = "Sum"
    }
  }
}

# --- Dashboard -----------------------------------------------------------------------

resource "aws_cloudwatch_dashboard" "app" {
  dashboard_name = "${var.name_prefix}-${var.environment}"
  dashboard_body = jsonencode({
    widgets = [
      {
        type = "metric", x = 0, y = 0, width = 12, height = 6,
        properties = {
          title  = "Requests by path",
          region = var.aws_region,
          view   = "timeSeries", stacked = true, period = 300,
          metrics = [
            for p in ["answered", "refused", "guardrail_blocked", "general"] :
            ["APRAQA", "RequestCount", "Environment", var.environment, "Path", p, { label = p, stat = "Sum" }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 0, width = 12, height = 6,
        properties = {
          title  = "Lambda: errors, throttles, invocations",
          region = var.aws_region, view = "timeSeries", period = 300,
          metrics = [
            ["AWS/Lambda", "Invocations", "FunctionName", local.fn, { stat = "Sum" }],
            ["AWS/Lambda", "Errors", "FunctionName", local.fn, { stat = "Sum" }],
            ["AWS/Lambda", "Throttles", "FunctionName", local.fn, { stat = "Sum" }]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 6, width = 12, height = 6,
        properties = {
          title  = "Latency (ms): p50 / p99",
          region = var.aws_region, view = "timeSeries", period = 300,
          metrics = [
            ["AWS/Lambda", "Duration", "FunctionName", local.fn, { stat = "p50", label = "p50" }],
            ["AWS/Lambda", "Duration", "FunctionName", local.fn, { stat = "p99", label = "p99" }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 6, width = 12, height = 6,
        properties = {
          title  = "Estimated spend (USD, daily sum) vs cap",
          region = var.aws_region, view = "timeSeries", period = 86400,
          metrics = [
            ["APRAQA", "EstimatedCostUSD", "Environment", var.environment, { stat = "Sum", label = "estimated spend" }]
          ],
          annotations = { horizontal = [{ label = "daily cap", value = var.global_daily_spend_cap_usd }] }
        }
      }
    ]
  })
}
