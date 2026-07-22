terraform {
  # Partial backend config — the S3 backend block is the one place Terraform forbids
  # variable interpolation, so concrete values come from backend.hcl (generated
  # per-account by scripts/bootstrap.sh; the real file is gitignored). Init with:
  #   terraform init -backend-config=backend.hcl
  backend "s3" {}
}
