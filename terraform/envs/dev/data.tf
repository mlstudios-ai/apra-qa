# Account ID is derived, never hardcoded (fork-portable; keeps it out of the repo).
data "aws_caller_identity" "current" {}
