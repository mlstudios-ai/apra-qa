# API Lambda + runtime IAM role + runtime secret + log group — see modules/compute.
# (The two CloudFront->Lambda invoke permissions live in modules/edge.)
module "compute" {
  source = "../../modules/compute"

  name_prefix              = var.name_prefix
  environment              = var.environment
  aws_region               = var.aws_region
  account_id               = data.aws_caller_identity.current.account_id
  ecr_repository_url       = data.aws_ecr_repository.app.repository_url
  api_image_digest         = var.api_image_digest
  api_reserved_concurrency = var.api_reserved_concurrency

  guardrail_id            = module.guardrails.guardrail_id
  guardrail_version       = module.guardrails.guardrail_version
  guardrail_arn           = module.guardrails.guardrail_arn
  input_guardrail_id      = module.guardrails.input_guardrail_id
  input_guardrail_version = module.guardrails.input_guardrail_version
  input_guardrail_arn     = module.guardrails.input_guardrail_arn

  checkpointer_table = module.data.checkpointer_name
  checkpointer_arn   = module.data.checkpointer_arn
  quota_table        = module.data.quota_name
  quota_arn          = module.data.quota_arn
  audit_table        = module.data.audit_name
  audit_arn          = module.data.audit_arn

  cognito_user_pool_id  = module.auth.user_pool_id
  cognito_user_pool_arn = module.auth.user_pool_arn
  cognito_client_id     = module.auth.client_id

  pinecone_index_name        = var.pinecone_index_name
  pinecone_namespace         = var.pinecone_namespace
  global_daily_spend_cap_usd = var.global_daily_spend_cap_usd
}
