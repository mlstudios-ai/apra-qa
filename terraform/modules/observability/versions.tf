# Module inherits the provider (and its default_tags / assume_role) from the calling root;
# it declares only the provider source it uses, never a provider block of its own.
terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}
