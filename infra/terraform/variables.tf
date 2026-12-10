variable "aws_region" {
  description = "AWS region for all resources. The factory uses one region."
  type        = string
  default     = "ap-southeast-1"
}

variable "budget_email" {
  description = "Email address for the budget alarm. Empty: no budget is created."
  type        = string
  default     = ""
}

variable "budget_limit_usd" {
  description = "Monthly cost limit in USD. The alarm goes off at 80 percent."
  type        = number
  default     = 5
}

variable "create_github_oidc_provider" {
  description = "Create the GitHub OIDC identity provider. Set false when the account already has one."
  type        = bool
  default     = true
}

variable "github_repository" {
  description = "GitHub repository that can assume the pipeline role, as owner/name."
  type        = string

  validation {
    condition     = can(regex("^[\\w.-]+/[\\w.-]+$", var.github_repository))
    error_message = "Use the form owner/name."
  }
}

variable "noncurrent_version_days" {
  description = "Days to keep an old version of an object in the bucket."
  type        = number
  default     = 30
}

variable "project_name" {
  description = "Name prefix and Project tag of all resources."
  type        = string
  default     = "ami-factory"
}

variable "vpc_cidr" {
  description = "CIDR block of the build VPC. The one subnet uses the full block."
  type        = string
  default     = "10.20.0.0/24"
}
