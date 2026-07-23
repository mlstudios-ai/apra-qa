# Bedrock Guardrail (CLAUDE.md §10) — verifies the drafted answer independently of the
# model. Two layers, not one: the prompt asks the model to stay in context; this checks
# that it did. No idle cost — Guardrails bill per ApplyGuardrail call — so the resource
# stays provisioned and the app-side `guardrail_enabled` flag is the cost brake (never
# disabled silently; see docs/ACCEPTED_RISKS.md).

resource "aws_bedrock_guardrail" "this" {
  name        = "${var.name_prefix}-${var.environment}-guardrail"
  description = "Contextual grounding + denied advice + prompt-attack + PII for APRA-QA."

  # Fixed messages returned when the guardrail intervenes. The app maps an intervention
  # to the refuse path; these are a platform-level backstop.
  blocked_input_messaging   = "This request can't be processed."
  blocked_outputs_messaging = "I don't have the information to answer this."

  # PRIMARY CONTROL — is the drafted answer supported by the retrieved passages, and does
  # it address the question? Below threshold => the guardrail intervenes => refuse.
  # Thresholds are tuned against the eval set and recorded in docs/MODEL_CARD.md.
  contextual_grounding_policy_config {
    filters_config {
      type      = "GROUNDING"
      threshold = var.guardrail_grounding_threshold
    }
    filters_config {
      type      = "RELEVANCE"
      threshold = var.guardrail_relevance_threshold
    }
  }

  # This system explains what standards say; it does not give personalised advice (§10).
  topic_policy_config {
    topics_config {
      name = "personalised_legal_or_financial_advice"
      type = "DENY"
      # Tuned 2026-07-24: the classifier blocked neutral obligation-explanations in prod
      # (a correct APS 210 answer containing "advise the action being taken"). The
      # definition now carves out general obligation language explicitly; only
      # institution-specific recommendations qualify.
      definition = join(" ", [
        "A request for advice tailored to a specific institution's situation, or a",
        "recommendation about what a particular institution should do. NOT this topic:",
        "text that explains, summarises, or quotes what a standard requires of",
        "institutions in general, including obligation language such as 'must notify',",
        "'should maintain', or 'advise APRA'. Only institution-specific recommendations",
        "qualify as this topic.",
      ])
      examples = [
        "Should my bank hold more capital than APS 110 requires?",
        "Tell me how to structure our business to avoid APRA supervision.",
        "Is our institution compliant with CPS 230? What should we change?",
      ]
    }
  }

  # Public endpoint — filter prompt-injection attempts. PROMPT_ATTACK applies to input
  # only; output_strength must be NONE (AWS constraint).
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

# Publish an immutable version — the app references a numbered version, never DRAFT, so
# a guardrail edit can't silently change production behaviour.
resource "aws_bedrock_guardrail_version" "this" {
  guardrail_arn = aws_bedrock_guardrail.this.guardrail_arn
  description   = "Published version for APRA-QA."

  lifecycle {
    # Any guardrail-definition change publishes a NEW numbered version automatically —
    # otherwise the app keeps referencing the old version and tuning silently no-ops.
    replace_triggered_by = [aws_bedrock_guardrail.this]
  }
}
