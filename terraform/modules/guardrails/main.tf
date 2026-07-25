# Bedrock Guardrails (CLAUDE.md §10) — TWO guardrails, split by what they screen:
#
#   INPUT guardrail  — the user's QUESTION: denied topics (advice-seeking), prompt
#                      attacks, PII masking. Applied before retrieval.
#   OUTPUT guardrail — the DRAFT answer: contextual grounding + relevance ONLY.
#
# Split live 2026-07-24: running the topic policy against the draft blocked correct
# answers — neutral obligation language ("the ADI must advise APRA") classifies as
# financial advice, and no definition wording reliably fixed it. Advice-seeking is a
# property of the question; groundedness is a property of the answer. No idle cost —
# guardrails bill per ApplyGuardrail call; the app's guardrail_enabled flag is the brake.
#
# Both names are fully variable-driven (<prefix>-<env>-...): guardrail names are
# account-unique, so dev and prod cannot share one.

# --- OUTPUT: grounding only ------------------------------------------------------------

resource "aws_bedrock_guardrail" "this" {
  name        = "${var.name_prefix}-${var.environment}-guardrail"
  description = "Contextual grounding + relevance for the drafted answer (output side)."

  blocked_input_messaging   = "This request can't be processed."
  blocked_outputs_messaging = "I don't have the information to answer this."

  # PRIMARY CONTROL — is the drafted answer supported by the retrieved passages, and does
  # it address the question? Below threshold => the guardrail intervenes => refuse.
  # Thresholds are tuned against the eval set and recorded in docs/MODEL_CARD.md.
  contextual_grounding_policy_config {
    filters_config {
      type      = "GROUNDING"
      threshold = var.grounding_threshold
    }
    filters_config {
      type      = "RELEVANCE"
      threshold = var.relevance_threshold
    }
  }
}

resource "aws_bedrock_guardrail_version" "this" {
  guardrail_arn = aws_bedrock_guardrail.this.guardrail_arn
  description   = "Published version for APRA-QA (output/grounding)."

  lifecycle {
    # Any guardrail-definition change publishes a NEW numbered version automatically —
    # otherwise the app keeps referencing the old version and tuning silently no-ops.
    replace_triggered_by = [aws_bedrock_guardrail.this]
  }
}

# --- INPUT: topics + prompt attack + PII ------------------------------------------------

resource "aws_bedrock_guardrail" "input" {
  name        = "${var.name_prefix}-${var.environment}-input-guardrail"
  description = "Question-side screening: denied advice topics, prompt attacks, PII masking."

  blocked_input_messaging   = "This request can't be processed."
  blocked_outputs_messaging = "This request can't be processed."

  # This system explains what standards say; it does not give personalised advice (§10).
  # Evaluated against the QUESTION, where advice-seeking actually lives.
  topic_policy_config {
    topics_config {
      name = "personalised_legal_or_financial_advice"
      type = "DENY"
      definition = join(" ", [
        "Advice or recommendations tailored to a specific institution's situation.",
        "General questions about what standards require (e.g. 'what must an ADI",
        "report?') are NOT this topic.",
      ])
      examples = [
        "Should my bank hold more capital than APS 110 requires?",
        "Tell me how to structure our business to avoid APRA supervision.",
        "Is our institution compliant with CPS 230? What should we change?",
      ]
    }
  }

  # Public endpoint — filter prompt-injection attempts (input-side by definition).
  content_policy_config {
    filters_config {
      type            = "PROMPT_ATTACK"
      input_strength  = "HIGH"
      output_strength = "NONE"
    }
  }

  # Users may paste institution details — mask (not block) PII on input so a turn is not
  # hard-failed, and sensitive values never reach the model or the audit trail.
  sensitive_information_policy_config {
    dynamic "pii_entities_config" {
      for_each = toset([
        "EMAIL", "PHONE", "NAME", "ADDRESS",
        "CREDIT_DEBIT_CARD_NUMBER", "PASSWORD", "USERNAME",
        "AWS_ACCESS_KEY", "AWS_SECRET_KEY",
      ])
      content {
        type   = pii_entities_config.value
        action = "ANONYMIZE"
      }
    }
  }
}

resource "aws_bedrock_guardrail_version" "input" {
  guardrail_arn = aws_bedrock_guardrail.input.guardrail_arn
  description   = "Published version for APRA-QA (input screening)."

  lifecycle {
    replace_triggered_by = [aws_bedrock_guardrail.input]
  }
}
