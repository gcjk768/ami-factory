# The pipeline reads its settings from these parameters. A repository variable
# with the same name wins.
locals {
  parameters = {
    "bucket"            = aws_s3_bucket.factory.bucket
    "instance-profile"  = aws_iam_instance_profile.instance.name
    "security-group-id" = aws_security_group.instance.id
    "subnet-id"         = aws_subnet.build.id
  }
}

resource "aws_ssm_parameter" "setting" {
  for_each = local.parameters

  name        = "${local.parameter_prefix}/${each.key}"
  description = "AMI factory setting: ${each.key}"
  type        = "String"
  value       = each.value
}
