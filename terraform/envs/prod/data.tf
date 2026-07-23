# Account ID is derived, never hardcoded (fork-portable; keeps it out of the repo).
data "aws_caller_identity" "current" {}

# The container registry is account-global and owned by the DEV env (one image serves
# both environments — §15 deploys the same digest that passed the eval gate on dev).
data "aws_ecr_repository" "app" {
  name = "${var.name_prefix}-app"
}
