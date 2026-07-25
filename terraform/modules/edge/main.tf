# Edge: one CloudFront distribution for SPA + API (CLAUDE.md §5). Function URLs can't take
# custom domains, and a single origin makes the app same-origin — no CORS at all.
#
#   /*      -> S3 (Next.js static export; private, CloudFront-only via OAC)
#   /api/*  -> Lambda Function URL (OAC SigV4, RESPONSE_STREAM passthrough)
#
# Also owns: the ACM cert (us-east-1), the Route53 validation + alias records, and the two
# CloudFront->Lambda invoke permissions (downstream of compute; kept here to keep the
# module dependency one-directional).

locals {
  use_domain = var.hosted_zone_name != ""
  app_fqdn   = "${var.app_subdomain}.${var.hosted_zone_name}"
  # "https://<id>.lambda-url.<region>.on.aws/" -> bare hostname for the origin.
  function_url_host = replace(replace(var.function_url, "https://", ""), "/", "")
}

# --- SPA bucket (private; CloudFront-only via OAC) ------------------------------------

# Access to this bucket happens only via CloudFront, whose own access logs (below) are
# the §11 audit trail — S3 server access logging would duplicate them.
#tfsec:ignore:aws-s3-enable-bucket-logging
resource "aws_s3_bucket" "web" {
  bucket = "${var.name_prefix}-${var.environment}-web-${var.account_id}"
}

resource "aws_s3_bucket_public_access_block" "web" {
  bucket                  = aws_s3_bucket.web.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "web" {
  bucket = aws_s3_bucket.web.id
  versioning_configuration {
    status = "Enabled"
  }
}

# SSE-S3, not a customer KMS key: the bucket holds the PUBLIC static frontend — a CMK
# adds key-management cost/complexity with zero confidentiality benefit here.
#tfsec:ignore:aws-s3-encryption-customer-key
resource "aws_s3_bucket_server_side_encryption_configuration" "web" {
  bucket = aws_s3_bucket.web.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

data "aws_iam_policy_document" "web_bucket" {
  statement {
    sid       = "CloudFrontOACRead"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.web.arn}/*"]
    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.app.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "web" {
  bucket = aws_s3_bucket.web.id
  policy = data.aws_iam_policy_document.web_bucket.json
}

# --- Access logs bucket (§11: separate bucket, lifecycle rule) ------------------------

# The log bucket itself: no versioning (append-only delivery + 90d lifecycle expiry —
# §11 asks for a lifecycle rule, not history), and no logging-of-the-log-bucket recursion.
#tfsec:ignore:aws-s3-enable-versioning tfsec:ignore:aws-s3-enable-bucket-logging
resource "aws_s3_bucket" "cf_logs" {
  bucket = "${var.name_prefix}-${var.environment}-cf-logs-${var.account_id}"
}

resource "aws_s3_bucket_public_access_block" "cf_logs" {
  bucket                  = aws_s3_bucket.cf_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "cf_logs" {
  bucket = aws_s3_bucket.cf_logs.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# CloudFront legacy log delivery writes via ACL; ObjectWriter + the delivery grant is the
# documented requirement (BPA above still blocks any public access).
resource "aws_s3_bucket_ownership_controls" "cf_logs" {
  bucket = aws_s3_bucket.cf_logs.id
  rule {
    object_ownership = "ObjectWriter"
  }
}

resource "aws_s3_bucket_acl" "cf_logs" {
  bucket     = aws_s3_bucket.cf_logs.id
  acl        = "log-delivery-write"
  depends_on = [aws_s3_bucket_ownership_controls.cf_logs]
}

resource "aws_s3_bucket_lifecycle_configuration" "cf_logs" {
  bucket = aws_s3_bucket.cf_logs.id
  rule {
    id     = "expire"
    status = "Enabled"
    filter {}
    expiration {
      days = 90
    }
  }
}

# --- OAC + security headers -----------------------------------------------------------

resource "aws_cloudfront_origin_access_control" "s3" {
  name                              = "${var.name_prefix}-${var.environment}-s3"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_origin_access_control" "lambda" {
  name                              = "${var.name_prefix}-${var.environment}-lambda"
  origin_access_control_origin_type = "lambda"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_response_headers_policy" "security" {
  name = "${var.name_prefix}-${var.environment}-security"

  security_headers_config {
    strict_transport_security {
      access_control_max_age_sec = 63072000 # 2y
      include_subdomains         = true
      preload                    = true
      override                   = true
    }
    content_type_options {
      override = true # X-Content-Type-Options: nosniff
    }
    frame_options {
      frame_option = "DENY"
      override     = true
    }
    referrer_policy {
      referrer_policy = "strict-origin-when-cross-origin"
      override        = true
    }
    content_security_policy {
      # Same-origin app; SSE via connect-src 'self'. script-src allows 'unsafe-inline'
      # because the Next.js export needs inline hydration (found live at Step 14).
      content_security_policy = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
      override                = true
    }
  }
}

# --- Distribution ---------------------------------------------------------------------

data "aws_cloudfront_cache_policy" "caching_optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_cache_policy" "caching_disabled" {
  name = "Managed-CachingDisabled"
}

# Required for Function URL origins: forwards everything except Host (the Function URL
# must receive its own hostname or SigV4 verification fails).
data "aws_cloudfront_origin_request_policy" "all_viewer_except_host" {
  name = "Managed-AllViewerExceptHostHeader"
}

# WAF deferred per the §19 register (ACCEPTED_RISKS.md: ~$5/mo vs demo budget; revisit on
# abuse). TLS: the custom-domain path enforces TLSv1.2_2021; the flagged TLSv1 minimum
# exists only on the no-domain fork fallback where CloudFront's default cert disallows a
# higher setting.
#tfsec:ignore:aws-cloudfront-enable-waf tfsec:ignore:aws-cloudfront-use-secure-tls-policy
resource "aws_cloudfront_distribution" "app" {
  enabled             = true
  comment             = "${var.name_prefix}-${var.environment} SPA + API"
  aliases             = local.use_domain ? [local.app_fqdn] : []
  default_root_object = "index.html"
  http_version        = "http2and3"
  # PriceClass_All is the only class with Australian edges — this is a Sydney-latency app.
  price_class = "PriceClass_All"

  origin {
    origin_id                = "web-s3"
    domain_name              = aws_s3_bucket.web.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.s3.id
  }

  origin {
    origin_id                = "api-lambda"
    domain_name              = local.function_url_host
    origin_access_control_id = aws_cloudfront_origin_access_control.lambda.id
    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      # Streaming responses: keep the read timeout above the Lambda timeout so CloudFront
      # never cuts a long generation mid-stream.
      origin_read_timeout      = 60
      origin_keepalive_timeout = 60
    }
  }

  default_cache_behavior {
    target_origin_id           = "web-s3"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    cache_policy_id            = data.aws_cloudfront_cache_policy.caching_optimized.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.security.id
    compress                   = true
  }

  ordered_cache_behavior {
    path_pattern               = "/api/*"
    target_origin_id           = "api-lambda"
    viewer_protocol_policy     = "https-only"
    allowed_methods            = ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"]
    cached_methods             = ["GET", "HEAD"]
    cache_policy_id            = data.aws_cloudfront_cache_policy.caching_disabled.id
    origin_request_policy_id   = data.aws_cloudfront_origin_request_policy.all_viewer_except_host.id
    response_headers_policy_id = aws_cloudfront_response_headers_policy.security.id
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = local.use_domain ? null : true
    acm_certificate_arn            = local.use_domain ? aws_acm_certificate_validation.app[0].certificate_arn : null
    ssl_support_method             = local.use_domain ? "sni-only" : null
    minimum_protocol_version       = local.use_domain ? "TLSv1.2_2021" : "TLSv1"
  }

  logging_config {
    bucket          = aws_s3_bucket.cf_logs.bucket_domain_name
    include_cookies = false
    prefix          = "cloudfront/"
  }

  depends_on = [aws_s3_bucket_acl.cf_logs]
}

# --- Domain + certificate (§11) -------------------------------------------------------
# The hosted zone already exists and is looked up, NEVER created or otherwise managed —
# only our validation CNAME and the app's alias records are added. Everything here is
# conditional on hosted_zone_name being set (a fork without a domain deploys on
# *.cloudfront.net).

data "aws_route53_zone" "root" {
  count = local.use_domain ? 1 : 0
  name  = var.hosted_zone_name
}

# ACM must be us-east-1 for CloudFront, regardless of stack region (§5).
resource "aws_acm_certificate" "app" {
  count             = local.use_domain ? 1 : 0
  provider          = aws.us_east_1
  domain_name       = local.app_fqdn
  validation_method = "DNS"

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "cert_validation" {
  for_each = local.use_domain ? {
    for dvo in aws_acm_certificate.app[0].domain_validation_options : dvo.domain_name => {
      name   = dvo.resource_record_name
      type   = dvo.resource_record_type
      record = dvo.resource_record_value
    }
  } : {}

  zone_id = data.aws_route53_zone.root[0].zone_id
  name    = each.value.name
  type    = each.value.type
  records = [each.value.record]
  ttl     = 300
}

resource "aws_acm_certificate_validation" "app" {
  count                   = local.use_domain ? 1 : 0
  provider                = aws.us_east_1
  certificate_arn         = aws_acm_certificate.app[0].arn
  validation_record_fqdns = [for r in aws_route53_record.cert_validation : r.fqdn]
}

resource "aws_route53_record" "app_a" {
  count   = local.use_domain ? 1 : 0
  zone_id = data.aws_route53_zone.root[0].zone_id
  name    = local.app_fqdn
  type    = "A"

  alias {
    name                   = aws_cloudfront_distribution.app.domain_name
    zone_id                = aws_cloudfront_distribution.app.hosted_zone_id
    evaluate_target_health = false
  }
}

resource "aws_route53_record" "app_aaaa" {
  count   = local.use_domain ? 1 : 0
  zone_id = data.aws_route53_zone.root[0].zone_id
  name    = local.app_fqdn
  type    = "AAAA"

  alias {
    name                   = aws_cloudfront_distribution.app.domain_name
    zone_id                = aws_cloudfront_distribution.app.hosted_zone_id
    evaluate_target_health = false
  }
}

# --- CloudFront -> Lambda invoke permissions ------------------------------------------
# Only CloudFront (via OAC, SigV4) may invoke the Function URL. TWO grants required — the
# AWS docs' example gives both, and empirically the URL returns 403 with only
# InvokeFunctionUrl (found live at Step 10; RESPONSE_STREAM invokes need InvokeFunction).
resource "aws_lambda_permission" "cloudfront_invoke_url" {
  statement_id           = "AllowCloudFrontOAC"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = var.function_name
  qualifier              = var.alias_name
  principal              = "cloudfront.amazonaws.com"
  source_arn             = aws_cloudfront_distribution.app.arn
  function_url_auth_type = "AWS_IAM"
}

resource "aws_lambda_permission" "cloudfront_invoke_function" {
  statement_id  = "AllowCloudFrontInvokeFunction"
  action        = "lambda:InvokeFunction"
  function_name = var.function_name
  qualifier     = var.alias_name
  principal     = "cloudfront.amazonaws.com"
  source_arn    = aws_cloudfront_distribution.app.arn
}
