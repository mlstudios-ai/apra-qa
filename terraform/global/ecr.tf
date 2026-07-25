# One repository for the single shared container image (API + ingestion differ only by
# entrypoint — CLAUDE.md §5). Account-global: the same digest that passes the eval gate
# on dev is what deploys to prod (§15), so one repo serves both environments. Immutable
# tags: images are referenced by digest and never by `latest`, so tag overwrite is
# disallowed. Scan on push. prevent_destroy — holds images across code rollbacks.

resource "aws_ecr_repository" "app" {
  name                 = "${var.name_prefix}-app"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  # SSE-S3-equivalent AES256: images are built from a public repo — no secret material —
  # so a customer KMS key is cost/complexity without benefit.
  #tfsec:ignore:aws-ecr-repository-customer-key
  encryption_configuration {
    encryption_type = "AES256"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Cost hygiene: don't accumulate orphaned image layers indefinitely.
resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Expire untagged images after 14 days"
        selection = {
          tagStatus   = "untagged"
          countType   = "sinceImagePushed"
          countUnit   = "days"
          countNumber = 14
        }
        action = { type = "expire" }
      },
      {
        rulePriority = 2
        description  = "Keep only the 20 most recent tagged images"
        selection = {
          tagStatus      = "tagged"
          tagPatternList = ["*"]
          countType      = "imageCountMoreThan"
          countNumber    = 20
        }
        action = { type = "expire" }
      }
    ]
  })
}
