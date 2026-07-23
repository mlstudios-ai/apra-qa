# Domain + certificate (CLAUDE.md §11). The hosted zone already exists and is looked up,
# NEVER created or otherwise managed — only our validation CNAME and the app's alias
# records are added; the rest of the zone is untouched. Everything here is conditional on
# hosted_zone_name being set (a fork without a domain deploys on *.cloudfront.net).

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
