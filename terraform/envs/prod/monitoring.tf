# SNS-email alarms + CloudWatch dashboard — see modules/observability.
module "observability" {
  source = "../../modules/observability"

  name_prefix                = var.name_prefix
  environment                = var.environment
  aws_region                 = var.aws_region
  alarm_email                = var.alarm_email
  global_daily_spend_cap_usd = var.global_daily_spend_cap_usd

  function_name      = module.compute.function_name
  checkpointer_table = module.data.checkpointer_name
  quota_table        = module.data.quota_name
  audit_table        = module.data.audit_name
}
