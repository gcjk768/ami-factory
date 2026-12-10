locals {
  common_tags = {
    Project   = var.project_name
    ManagedBy = "Terraform"
  }

  bucket_name       = "${var.project_name}-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
  github_oidc_host  = "token.actions.githubusercontent.com"
  oidc_provider_arn = var.create_github_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : data.aws_iam_openid_connect_provider.github[0].arn
  parameter_prefix  = "/${var.project_name}"
}
