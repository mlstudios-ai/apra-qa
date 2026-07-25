# Cost cap BEFORE anything can call a model (CLAUDE.md §13). Budget notifications use
# direct email subscribers — AWS Budgets delivers without an SNS subscribe-confirm
# handshake, so a cost control can't be silently disarmed by a missed confirmation.
# Operational CloudWatch alarms get an SNS topic per env (Step 13, §16).
#
# ACCOUNT-GLOBAL, project-scoped: a single budget tracks THIS project's spend across all
# environments (resources tagged Project=<name_prefix> via provider default_tags), not
# per-env and not the whole account. This is why it lives in global/ (not envs/dev) and
# is named <prefix>-monthly with no environment suffix. Requires the `Project`
# cost-allocation tag to be ACTIVATED in Billing → Cost allocation tags (~24h to populate).

resource "aws_budgets_budget" "monthly" {
  name         = "${var.name_prefix}-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.budget_monthly_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Track only this project's tagged spend (shared account).
  # Filter format is "user:<TagKey>$<TagValue>" → e.g. "user:Project$apraqa".
  cost_filter {
    name   = "TagKeyValue"
    values = [format("user:Project$%s", var.name_prefix)]
  }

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
