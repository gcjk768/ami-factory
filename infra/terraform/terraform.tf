terraform {
  required_version = ">= 1.12"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # The state is a local file. Use a remote backend when more than one person applies it.
  # For a team: move the state to an S3 backend with a lock.
}
