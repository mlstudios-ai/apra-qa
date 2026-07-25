# Cognito (§12) — one user pool, one pre-created demo user, full JWT verification in the
# API. The browser never sees credentials: the backend performs AdminInitiateAuth with
# values from Secrets Manager (set by scripts/setup-demo-user.sh — the password exists in
# Cognito + the secret only, never in Terraform state).

resource "aws_cognito_user_pool" "app" {
  name = "${var.name_prefix}-${var.environment}"

  # Closed pool: the demo user is created here; nobody can sign themselves up.
  admin_create_user_config {
    allow_admin_create_user_only = true
  }

  password_policy {
    minimum_length    = 20 # the password is machine-generated; length is the defence
    require_lowercase = true
    require_numbers   = true
    require_symbols   = false
    require_uppercase = true
  }

  deletion_protection = "INACTIVE" # dev: reversible via TF revert (PLAN Step 11)
}

resource "aws_cognito_user_pool_client" "app" {
  name         = "${var.name_prefix}-${var.environment}-api"
  user_pool_id = aws_cognito_user_pool.app.id

  # Server-side exchange only — no browser flow, no client secret needed (the Function
  # URL is the only caller and it authenticates via IAM to Cognito's admin API).
  explicit_auth_flows = [
    "ALLOW_ADMIN_USER_PASSWORD_AUTH",
    "ALLOW_REFRESH_TOKEN_AUTH",
  ]

  access_token_validity  = 24 # hours — matches the 24h session window
  id_token_validity      = 24
  refresh_token_validity = 30 # days (unit below)

  token_validity_units {
    access_token  = "hours"
    id_token      = "hours"
    refresh_token = "days"
  }

  prevent_user_existence_errors = "ENABLED"
}

resource "aws_cognito_user" "demo" {
  user_pool_id = aws_cognito_user_pool.app.id
  username     = "demo"

  # No password here — Terraform state must not hold it (§2.8). It is set permanent by
  # scripts/setup-demo-user.sh, which also writes it into the app secret.
  message_action = "SUPPRESS" # no invitation email to a synthetic user

  lifecycle {
    ignore_changes = [password, temporary_password]
  }
}
