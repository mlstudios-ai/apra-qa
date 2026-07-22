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

  # Assume the provisioning role so the dev user holds no elevated STANDING privilege —
  # the power lives on the assumed role (see scripts/iam/). Empty arn = use ambient
  # credentials, so a fork can opt out of the assume-role pattern.
  dynamic "assume_role" {
    for_each = var.deployer_role_arn != "" ? [1] : []
    content {
      role_arn = var.deployer_role_arn
    }
  }

  default_tags {
    tags = {
      Project     = var.name_prefix
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
