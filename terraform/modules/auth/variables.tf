variable "name_prefix" {
  description = "Prefix for all resource names (e.g. apraqa)."
  type        = string
}

variable "environment" {
  description = "Environment name (dev/prod); part of the pool/client names."
  type        = string
}
