# Bedrock output + input guardrails — see modules/guardrails.
module "guardrails" {
  source              = "../../modules/guardrails"
  name_prefix         = var.name_prefix
  environment         = var.environment
  grounding_threshold = var.guardrail_grounding_threshold
  relevance_threshold = var.guardrail_relevance_threshold
}
