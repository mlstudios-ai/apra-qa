# CloudFront + ACM + Route53 + the CloudFront->Lambda invoke permissions — see
# modules/edge. The module needs the us_east_1 provider (ACM cert) in addition to the
# default, passed via `providers`.
module "edge" {
  source = "../../modules/edge"
  providers = {
    aws           = aws
    aws.us_east_1 = aws.us_east_1
  }

  name_prefix      = var.name_prefix
  environment      = var.environment
  account_id       = data.aws_caller_identity.current.account_id
  hosted_zone_name = var.hosted_zone_name
  app_subdomain    = var.app_subdomain

  function_url  = module.compute.function_url
  function_name = module.compute.function_name
  alias_name    = module.compute.alias_name
}
