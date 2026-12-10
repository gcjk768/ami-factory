output "aws_region" {
  description = "Region of the factory. Set it as the repository variable AWS_REGION."
  value       = var.aws_region
}

output "bucket_name" {
  description = "Bucket for userdata scripts and pipeline state"
  value       = aws_s3_bucket.factory.bucket
}

output "instance_profile_name" {
  description = "Instance profile of builders and test instances"
  value       = aws_iam_instance_profile.instance.name
}

output "pipeline_role_arn" {
  description = "Role that GitHub Actions assumes. Set it as the repository variable AWS_ROLE_ARN."
  value       = aws_iam_role.pipeline.arn
}

output "security_group_id" {
  description = "Security group of builders and test instances"
  value       = aws_security_group.instance.id
}

output "subnet_id" {
  description = "Build subnet"
  value       = aws_subnet.build.id
}
