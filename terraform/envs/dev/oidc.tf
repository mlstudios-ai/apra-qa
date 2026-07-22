# GitHub Actions OIDC — CI authenticates with NO long-lived AWS keys (CLAUDE.md §7).
#
# The OIDC provider is account-global (one per account). This shared dev account already
# has one, so we REFERENCE it via a data source (read-only — never manage a shared
# resource). A fork whose account lacks one sets create_github_oidc_provider = true.

data "tls_certificate" "github_oidc" {
  count = var.create_github_oidc_provider ? 1 : 0
  url   = "https://token.actions.githubusercontent.com/.well-known/openid-configuration"
}

resource "aws_iam_openid_connect_provider" "github" {
  count           = var.create_github_oidc_provider ? 1 : 0
  url             = "https://token.actions.githubusercontent.com"
  client_id_list  = ["sts.amazonaws.com"]
  thumbprint_list = [data.tls_certificate.github_oidc[0].certificates[0].sha1_fingerprint]
}

data "aws_iam_openid_connect_provider" "github" {
  count = var.create_github_oidc_provider ? 0 : 1
  url   = "https://token.actions.githubusercontent.com"
}

locals {
  github_oidc_arn = var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
}

# CI role — assumed by GitHub Actions for this repo. Read-only + `terraform plan` ONLY.
# It cannot apply; the write-scoped deploy role is separate (Step 12).
data "aws_iam_policy_document" "ci_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github_oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Only workflows in this repo may assume it.
    condition {
      test     = "StringLike"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repo}:*"]
    }
  }
}

resource "aws_iam_role" "ci" {
  name               = "${var.name_prefix}-ci"
  description        = "GitHub Actions CI (read-only + terraform plan) for ${var.github_repo}"
  assume_role_policy = data.aws_iam_policy_document.ci_trust.json
}

# ReadOnlyAccess is enough for `terraform plan` (refresh reads resources + state). It
# excludes ALL mutations and secret VALUES. Writes belong to the deploy role, not CI.
resource "aws_iam_role_policy_attachment" "ci_readonly" {
  role       = aws_iam_role.ci.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ReadOnlyAccess omits a few service reads that `terraform plan` needs to refresh state.
# Grant CI exactly those reads, scoped to our own resources — never any write.
resource "aws_iam_role_policy" "ci_extra_reads" {
  name = "${var.name_prefix}-ci-extra-reads"
  role = aws_iam_role.ci.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "BudgetsRead"
        Effect   = "Allow"
        Action   = ["budgets:ViewBudget"]
        Resource = "arn:aws:budgets::${data.aws_caller_identity.current.account_id}:budget/${var.name_prefix}-*"
      },
      {
        # ReadOnlyAccess lacks these Bedrock guardrail reads; plan calls them when
        # refreshing aws_bedrock_guardrail (GetGuardrail) and its tags.
        Sid      = "BedrockGuardrailRead"
        Effect   = "Allow"
        Action   = ["bedrock:GetGuardrail", "bedrock:ListTagsForResource"]
        Resource = "arn:aws:bedrock:*:${data.aws_caller_identity.current.account_id}:guardrail/*"
      },
    ]
  })
}
