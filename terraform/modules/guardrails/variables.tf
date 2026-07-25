variable "name_prefix" {
  description = "Prefix for all resource names (e.g. apraqa)."
  type        = string
}

variable "environment" {
  description = "Environment name (dev/prod); part of both guardrail names."
  type        = string
}

variable "grounding_threshold" {
  description = "Contextual-grounding threshold (0-1) for the output guardrail."
  type        = number
}

variable "relevance_threshold" {
  description = "Relevance threshold (0-1) for the output guardrail."
  type        = number
}
