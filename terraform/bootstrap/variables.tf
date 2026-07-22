variable "name_prefix" {
  description = "Prefix for all resource names. Change this to launch an isolated fork without colliding with anyone else's resources."
  type        = string
  default     = "apraqa"
}

variable "aws_region" {
  description = "Region for the Terraform state bucket and lock table."
  type        = string
  default     = "ap-southeast-2"
}
