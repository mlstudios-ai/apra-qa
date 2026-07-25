terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  # Assume the provisioning role so no human holds standing elevated privilege — the
  # power lives on the assumed role (scripts/iam/). Empty arn = ambient credentials,
  # so a fork can opt out of the assume-role pattern.
  dynamic "assume_role" {
    for_each = var.deployer_role_arn != "" ? [1] : []
    content {
      role_arn = var.deployer_role_arn
    }
  }

  # These resources are account-global, not tied to an environment — hence Component
  # rather than the per-env Environment tag the env roots use.
  default_tags {
    tags = {
      Project   = var.name_prefix
      Component = "account-global"
      ManagedBy = "terraform"
    }
  }
}
