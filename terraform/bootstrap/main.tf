terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
  # No backend block: the bootstrap uses LOCAL state by design (the one exception,
  # CLAUDE.md §15 / PLAN.md Step 1). Its state creates the very bucket that every
  # other config then uses as its S3 backend. The local *.tfstate is gitignored.
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project   = var.name_prefix
      Component = "tf-remote-state"
      ManagedBy = "terraform"
    }
  }
}

# Account ID is derived, never hardcoded — a fork automatically uses its own account.
data "aws_caller_identity" "current" {}

locals {
  state_bucket = "${var.name_prefix}-tfstate-${data.aws_caller_identity.current.account_id}"
  lock_table   = "${var.name_prefix}-tflock"
}

# Access logging on the state bucket is deferred: it needs a separate logs bucket
# (chicken-and-egg in the bootstrap), and CloudTrail S3 data events cover auditing if
# needed. Recorded in docs/ACCEPTED_RISKS.md.
#tfsec:ignore:AVD-AWS-0089
resource "aws_s3_bucket" "state" {
  bucket = local.state_bucket

  # Data-bearing: a code rollback must never delete state. Removal is a deliberate,
  # separate act (flip the flag, then destroy) — PLAN.md.
  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

# SSE-S3 (AES256) is sufficient for Terraform state; a customer-managed KMS key adds
# cost/rotation overhead not warranted for a demo. Recorded in docs/ACCEPTED_RISKS.md.
#tfsec:ignore:AVD-AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    object_ownership = "BucketOwnerEnforced" # ACLs disabled; owner-enforced
  }
}

# Deny any non-TLS access to the state bucket.
resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource = [
        aws_s3_bucket.state.arn,
        "${aws_s3_bucket.state.arn}/*",
      ]
      Condition = {
        Bool = { "aws:SecureTransport" = "false" }
      }
    }]
  })
  depends_on = [aws_s3_bucket_public_access_block.state]
}

# Lock table holds only transient state-lock rows: default at-rest encryption (AWS-owned
# key) is sufficient, a CMK is unwarranted, and PITR buys nothing. Recorded in
# docs/ACCEPTED_RISKS.md.
#tfsec:ignore:AVD-AWS-0023
#tfsec:ignore:AVD-AWS-0024
#tfsec:ignore:AVD-AWS-0025
resource "aws_dynamodb_table" "lock" {
  name         = local.lock_table
  billing_mode = "PAY_PER_REQUEST" # scale-to-zero; no provisioned throughput cost
  hash_key     = "LockID"

  attribute {
    name = "LockID"
    type = "S"
  }

  lifecycle {
    prevent_destroy = true
  }
}
