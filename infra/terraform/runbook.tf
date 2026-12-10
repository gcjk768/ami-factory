# The bake runbook (SSM Automation). One run bakes one image:
# launch a builder, wait for SSM, run the install scripts from S3, stop,
# create the AMI, tag it, terminate the builder.
# Each step after the launch goes to "terminate" when it fails or is cancelled.
# scripts/bake.py also terminates the builder by its tags, as a second safety.
locals {
  runbook_name   = "${var.project_name}-bake"
  runbook_escape = { onFailure = "step:terminate", onCancel = "step:terminate" }
  builder_tags = {
    Name            = "${var.project_name}-builder-{{ Image }}"
    Project         = var.project_name
    Purpose         = "builder"
    Image           = "{{ Image }}"
    RunId           = "{{ RunId }}"
    AutoTerminateAt = "{{ AutoTerminateAt }}"
  }
  ami_tags = {
    Name        = "${var.project_name}-{{ Image }}-{{ RunId }}"
    Project     = var.project_name
    Image       = "{{ Image }}"
    RunId       = "{{ RunId }}"
    SourceAmiId = "{{ SourceAmiId }}"
    Status      = "baked"
  }
}

resource "aws_ssm_document" "bake" {
  name            = local.runbook_name
  document_type   = "Automation"
  document_format = "JSON"

  content = jsonencode({
    schemaVersion = "0.3"
    description   = "Bake one image of the AMI factory"
    assumeRole    = aws_iam_role.automation.arn
    parameters = {
      Image           = { type = "String", allowedPattern = "^[a-z0-9-]{1,40}$" }
      InstanceType    = { type = "String", allowedPattern = "^t3\\.(micro|small)$" }
      SourceAmiId     = { type = "String", allowedPattern = "^ami-[0-9a-f]{8,17}$" }
      RunId           = { type = "String", allowedPattern = "^[A-Za-z0-9-]{1,40}$" }
      AutoTerminateAt = { type = "String", allowedPattern = "^[0-9TZ:-]{20}$" }
    }
    mainSteps = [
      {
        name           = "launch"
        action         = "aws:runInstances"
        timeoutSeconds = 900
        onFailure      = "Abort"
        inputs = {
          ImageId                = "{{ SourceAmiId }}"
          InstanceType           = "{{ InstanceType }}"
          MinInstanceCount       = 1
          MaxInstanceCount       = 1
          IamInstanceProfileName = aws_iam_instance_profile.instance.name
          MetadataOptions        = { HttpTokens = "required", HttpEndpoint = "enabled" }
          # No NAT gateway (cost): the builder gets a public address. The
          # security group has no inbound rule.
          NetworkInterfaces = [{
            DeviceIndex              = 0
            SubnetId                 = aws_subnet.build.id
            Groups                   = [aws_security_group.instance.id]
            AssociatePublicIpAddress = true
          }]
          TagSpecifications = [{
            ResourceType = "instance"
            Tags         = [for key, value in local.builder_tags : { Key = key, Value = value }]
          }]
        }
      },
      merge(local.runbook_escape, {
        name           = "waitForSsm"
        action         = "aws:waitForAwsResourceProperty"
        timeoutSeconds = 600
        inputs = {
          Service                       = "ssm"
          Api                           = "DescribeInstanceInformation"
          InstanceInformationFilterList = [{ key = "InstanceIds", valueSet = ["{{ launch.InstanceIds }}"] }]
          PropertySelector              = "$.InstanceInformationList[0].PingStatus"
          DesiredValues                 = ["Online"]
        }
      }),
      merge(local.runbook_escape, {
        name           = "runScripts"
        action         = "aws:runCommand"
        timeoutSeconds = 2400
        inputs = {
          DocumentName = "AWS-RunRemoteScript"
          InstanceIds  = ["{{ launch.InstanceIds }}"]
          Parameters = {
            sourceType       = "S3"
            sourceInfo       = jsonencode({ path = "https://${aws_s3_bucket.factory.bucket}.s3.${var.aws_region}.amazonaws.com/userdata/{{ RunId }}/" })
            commandLine      = "bash run.sh {{ Image }}"
            executionTimeout = "1800"
          }
        }
      }),
      merge(local.runbook_escape, {
        name   = "stop"
        action = "aws:changeInstanceState"
        inputs = { InstanceIds = ["{{ launch.InstanceIds }}"], DesiredState = "stopped" }
      }),
      merge(local.runbook_escape, {
        name           = "createImage"
        action         = "aws:createImage"
        timeoutSeconds = 1800
        inputs = {
          InstanceId       = "{{ launch.InstanceIds }}"
          ImageName        = "${var.project_name}-{{ Image }}-{{ RunId }}"
          ImageDescription = "{{ Image }} from {{ SourceAmiId }}"
          NoReboot         = true
        }
      }),
      merge(local.runbook_escape, {
        name   = "tagImage"
        action = "aws:createTags"
        inputs = {
          ResourceType = "EC2"
          ResourceIds  = ["{{ createImage.ImageId }}"]
          Tags         = [for key, value in local.ami_tags : { Key = key, Value = value }]
        }
      }),
      {
        name   = "terminate"
        action = "aws:changeInstanceState"
        isEnd  = true
        inputs = { InstanceIds = ["{{ launch.InstanceIds }}"], DesiredState = "terminated" }
      },
    ]
    outputs = ["createImage.ImageId"]
  })
}

# Role that the runbook uses. Only Systems Manager in this account can assume it.
data "aws_iam_policy_document" "automation_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ssm.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }
  }
}

resource "aws_iam_role" "automation" {
  name               = "${var.project_name}-automation"
  description        = "Role of the bake runbook"
  assume_role_policy = data.aws_iam_policy_document.automation_trust.json
}

data "aws_iam_policy_document" "automation" {
  statement {
    sid = "LaunchAndImage"
    actions = [
      "ec2:CreateImage",
      "ec2:CreateTags",
      "ec2:DescribeImages",
      "ec2:DescribeInstanceStatus",
      "ec2:DescribeInstances",
      "ec2:RunInstances",
      "ssm:DescribeInstanceInformation",
      "ssm:ListCommandInvocations",
      "ssm:ListCommands",
    ]
    resources = ["*"]
  }

  statement {
    sid       = "StopAndTerminateOnlyFactoryInstances"
    actions   = ["ec2:StopInstances", "ec2:TerminateInstances"]
    resources = ["arn:aws:ec2:${var.aws_region}:${data.aws_caller_identity.current.account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project_name]
    }
  }

  statement {
    sid       = "UseTheRemoteScriptDocument"
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ssm:${var.aws_region}::document/AWS-RunRemoteScript"]
  }

  statement {
    sid       = "RunScriptsOnlyOnFactoryInstances"
    actions   = ["ssm:SendCommand"]
    resources = ["arn:aws:ec2:${var.aws_region}:${data.aws_caller_identity.current.account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project_name]
    }
  }

  statement {
    sid       = "GiveTheInstanceRoleToTheBuilder"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.instance.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role_policy" "automation" {
  name   = "bake"
  role   = aws_iam_role.automation.id
  policy = data.aws_iam_policy_document.automation.json
}

# What the pipeline role gets for the bake: start and read the runbook, and
# terminate builders that the factory made.
data "aws_iam_policy_document" "pipeline_bake" {
  statement {
    sid       = "StartTheRunbook"
    actions   = ["ssm:StartAutomationExecution"]
    resources = ["arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:automation-definition/${local.runbook_name}:*"]
  }

  statement {
    sid       = "ReadAndStopRuns"
    actions   = ["ssm:GetAutomationExecution", "ssm:StopAutomationExecution"]
    resources = ["arn:aws:ssm:${var.aws_region}:${data.aws_caller_identity.current.account_id}:automation-execution/*"]
  }

  statement {
    sid       = "GiveTheAutomationRoleToTheRunbook"
    actions   = ["iam:PassRole"]
    resources = [aws_iam_role.automation.arn]

    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["ssm.amazonaws.com"]
    }
  }

  statement {
    sid       = "TerminateOnlyFactoryInstances"
    actions   = ["ec2:TerminateInstances"]
    resources = ["arn:aws:ec2:${var.aws_region}:${data.aws_caller_identity.current.account_id}:instance/*"]

    condition {
      test     = "StringEquals"
      variable = "aws:ResourceTag/Project"
      values   = [var.project_name]
    }
  }
}

resource "aws_iam_role_policy" "pipeline_bake" {
  name   = "bake"
  role   = aws_iam_role.pipeline.id
  policy = data.aws_iam_policy_document.pipeline_bake.json
}
