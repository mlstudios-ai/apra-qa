# DynamoDB, on-demand — persistence that scales to zero (CLAUDE.md §5: not Postgres).
#
# Checkpointer table: LangGraph conversation state, one item per checkpoint / pending
# write (see backend/app/agent/checkpointer.py for the key schema). TTL-expired — demo
# conversations die with the 24h session window, so no prevent_destroy: losing this table
# loses in-flight conversations, never durable data. Quota/audit tables arrive at Step 11
# WITH prevent_destroy — different data class.

# Quota + audit tables (§12, §13, §17) — prevent_destroy per PLAN Step 11: a code
# rollback must never delete quota state or the audit trail (different data class from
# the ephemeral checkpointer below).

resource "aws_dynamodb_table" "quota" {
  name         = "${var.name_prefix}-${var.environment}-quota"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  #tfsec:ignore:aws-dynamodb-table-customer-key
  server_side_encryption {
    enabled = true
  }

  # Counters are reconstructible (sessions expire in 24h anyway); PITR is cost without value.
  #tfsec:ignore:aws-dynamodb-enable-recovery
  point_in_time_recovery {
    enabled = false
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_dynamodb_table" "audit" {
  name         = "${var.name_prefix}-${var.environment}-audit"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  # §17: retention defined and enforced via TTL (settings.audit_retention_days).
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  #tfsec:ignore:aws-dynamodb-table-customer-key
  server_side_encryption {
    enabled = true
  }

  # The audit trail IS the record — PITR on for §17 durability.
  point_in_time_recovery {
    enabled = true
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_dynamodb_table" "checkpointer" {
  name         = "${var.name_prefix}-${var.environment}-checkpoints"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  # AWS-managed key satisfies §17 at-rest encryption; a CMK adds cost without a
  # confidentiality gain for 24h-TTL conversational state.
  #tfsec:ignore:aws-dynamodb-table-customer-key
  server_side_encryption {
    enabled = true
  }

  # Ephemeral conversational state (24h TTL) — PITR would be recurring cost without value.
  #tfsec:ignore:aws-dynamodb-enable-recovery
  point_in_time_recovery {
    enabled = false
  }
}
