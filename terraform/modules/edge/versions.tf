# Edge needs TWO aws provider configs: the default (CloudFront/S3/Route53 are global or
# stack-region) and us_east_1 for the ACM certificate (CloudFront requires its cert there,
# §5). The caller passes both via the module block's `providers = { ... }`.
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source                = "hashicorp/aws"
      configuration_aliases = [aws.us_east_1]
    }
  }
}
