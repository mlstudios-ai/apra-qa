output "guardrail_id" {
  description = "Output-side (grounding) guardrail id (BEDROCK_GUARDRAIL_ID)."
  value       = aws_bedrock_guardrail.this.guardrail_id
}

output "guardrail_version" {
  description = "Output-side guardrail published version (BEDROCK_GUARDRAIL_VERSION)."
  value       = aws_bedrock_guardrail_version.this.version
}

output "guardrail_arn" {
  description = "Output-side guardrail ARN (runtime ApplyGuardrail grant)."
  value       = aws_bedrock_guardrail.this.guardrail_arn
}

output "input_guardrail_id" {
  description = "Input-side guardrail id (BEDROCK_INPUT_GUARDRAIL_ID)."
  value       = aws_bedrock_guardrail.input.guardrail_id
}

output "input_guardrail_version" {
  description = "Input-side guardrail published version (BEDROCK_INPUT_GUARDRAIL_VERSION)."
  value       = aws_bedrock_guardrail_version.input.version
}

output "input_guardrail_arn" {
  description = "Input-side guardrail ARN (runtime ApplyGuardrail grant)."
  value       = aws_bedrock_guardrail.input.guardrail_arn
}
