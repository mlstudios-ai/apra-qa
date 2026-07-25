# Account ID is derived, never hardcoded (fork-portable; keeps it out of the repo).
data "aws_caller_identity" "current" {}

# The container registry is account-global (terraform/global owns it). Both envs
# reference it by name — the same image serves dev and prod (§15).
data "aws_ecr_repository" "app" {
  name = "${var.name_prefix}-app"
}
