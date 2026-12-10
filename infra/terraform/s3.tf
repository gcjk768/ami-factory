# Bucket for the userdata scripts and the pipeline state.
# Versions are on: the sync check and the test mode use the version IDs.
resource "aws_s3_bucket" "factory" {
  bucket = local.bucket_name
}

resource "aws_s3_bucket_versioning" "factory" {
  bucket = aws_s3_bucket.factory.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "factory" {
  bucket = aws_s3_bucket.factory.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Accepted finding: the bucket holds install scripts and pipeline state, no
# secrets. SSE-S3 has no monthly key cost. Use a KMS key for sensitive data.
#trivy:ignore:AWS-0132
resource "aws_s3_bucket_server_side_encryption_configuration" "factory" {
  bucket = aws_s3_bucket.factory.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "factory" {
  bucket = aws_s3_bucket.factory.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_version_days
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  depends_on = [aws_s3_bucket_versioning.factory]
}

data "aws_iam_policy_document" "bucket_tls_only" {
  statement {
    sid       = "DenyRequestsWithoutTls"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.factory.arn, "${aws_s3_bucket.factory.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "factory" {
  bucket = aws_s3_bucket.factory.id
  policy = data.aws_iam_policy_document.bucket_tls_only.json

  depends_on = [aws_s3_bucket_public_access_block.factory]
}
