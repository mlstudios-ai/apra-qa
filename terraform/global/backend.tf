# Partial backend config — the S3 backend block is the one place Terraform forbids
# variable interpolation, so concrete values (bucket = <prefix>-tfstate-<account>,
# key = global/terraform.tfstate) are supplied at init time by scripts/tf.sh, so the
# account id is never committed. Init with:  scripts/tf.sh global init
terraform {
  backend "s3" {}
}
