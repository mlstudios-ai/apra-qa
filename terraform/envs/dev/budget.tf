# Cost cap BEFORE anything can call a model (CLAUDE.md §13). This is intentionally the
# first real resource in the env. Budget notifications use direct email subscribers —
# AWS Budgets delivers without an SNS subscribe-confirm handshake, so a cost control
# can't be silently disarmed by a missed confirmation. Operational CloudWatch alarms
# get an SNS topic later (Step 13, §16).

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name_prefix}-monthly-${var.environment}"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_monthly_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Alert early (80% actual), at the cap (100% actual), and when forecast to exceed.
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alarm_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alarm_email]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alarm_email]
  }
}
