variable "name_prefix" {
  description = "Prefix for all resource names (default apraqa). Set per-fork to isolate resources."
  type        = string
  default     = "apraqa"
}

variable "aws_region" {
  description = "Primary AWS region for the application stack."
  type        = string
  default     = "ap-southeast-2"
}

variable "environment" {
  description = "Environment name; part of resource names and the remote-state key."
  type        = string
  default     = "dev"
}
