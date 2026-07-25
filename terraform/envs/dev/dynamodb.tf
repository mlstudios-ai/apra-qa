# DynamoDB tables (checkpointer / quota / audit) — see modules/data.
module "data" {
  source      = "../../modules/data"
  name_prefix = var.name_prefix
  environment = var.environment
}
