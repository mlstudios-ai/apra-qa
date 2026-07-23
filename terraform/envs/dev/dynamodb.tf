# DynamoDB, on-demand — persistence that scales to zero (CLAUDE.md §5: not Postgres).
#
# Checkpointer table: LangGraph conversation state, one item per checkpoint / pending
# write (see backend/app/agent/checkpointer.py for the key schema). TTL-expired — demo
# conversations die with the 24h session window, so no prevent_destroy: losing this table
# loses in-flight conversations, never durable data. Quota/audit tables arrive at Step 11
# WITH prevent_destroy — different data class.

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
