# Cognito user pool + client + demo user — see modules/auth.
module "auth" {
  source      = "../../modules/auth"
  name_prefix = var.name_prefix
  environment = var.environment
}
