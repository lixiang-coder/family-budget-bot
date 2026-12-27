terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  backend "s3" {
    bucket       = "shared-tfstate-my-de-bootcamp"
    key          = "family-budget/terraform.tfstate"
    region       = "eu-central-1"
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.common_tags
  }
}

resource "aws_s3_bucket" "data_landing_zone" {
  bucket = local.s3_landing_bucket_name
  # A bucket that still holds objects cannot be destroyed.
  force_destroy = false
}

# Keeps the previous version of an overwritten or deleted object, so it can be restored.
resource "aws_s3_bucket_versioning" "data_landing_zone_versioning" {
  bucket = aws_s3_bucket.data_landing_zone.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "data_landing_zone_lifecycle" {
  bucket = aws_s3_bucket.data_landing_zone.id

  rule {
    id     = "expire-old-versions"
    status = "Enabled"

    filter {}

    # Applies only to replaced versions; current objects never expire.
    noncurrent_version_expiration {
      noncurrent_days = var.noncurrent_version_retention_days
    }

    expiration {
      expired_object_delete_marker = true
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  depends_on = [aws_s3_bucket_versioning.data_landing_zone_versioning]
}

resource "aws_s3_bucket_public_access_block" "data_landing_zone_access_block" {
  bucket = aws_s3_bucket.data_landing_zone.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "data_landing_zone_tls_only" {
  statement {
    principals {
      type        = "*"
      identifiers = ["*"]
    }

    effect = "Deny"
    actions = [
      "s3:*"
    ]

    resources = [
      aws_s3_bucket.data_landing_zone.arn,
      "${aws_s3_bucket.data_landing_zone.arn}/*"
    ]

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "data_landing_zone_tls_only" {
  bucket = aws_s3_bucket.data_landing_zone.id
  policy = data.aws_iam_policy_document.data_landing_zone_tls_only.json
}

resource "aws_iam_user" "data_loader" {
  name          = local.iam_data_loader_name
  force_destroy = true
}

resource "aws_iam_access_key" "data_loader_keys" {
  user = aws_iam_user.data_loader.name
}

data "aws_iam_policy_document" "data_loader_policy" {
  statement {
    effect = "Allow"
    actions = [
      "s3:PutObject"
    ]
    resources = ["${aws_s3_bucket.data_landing_zone.arn}/*"]
  }
}

resource "aws_iam_user_policy" "data_loader_policy" {
  name   = local.iam_data_loader_policy
  user   = aws_iam_user.data_loader.name
  policy = data.aws_iam_policy_document.data_loader_policy.json
}

resource "aws_s3_object" "anonymize_statements_zip" {
  bucket      = aws_s3_bucket.data_landing_zone.id
  key         = "lambda/anonymize_statements.zip"
  source      = "${path.module}/../dist/anonymize_statements.zip"
  source_hash = filemd5("${path.module}/../dist/anonymize_statements.zip")

  # GitHub Actions replaces the package after the first upload.
  lifecycle {
    ignore_changes = [source_hash, tags_all]
  }
}

data "aws_iam_policy_document" "anonymize_statements_assume_role" {
  statement {
    effect = "Allow"
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "anonymize_statements" {
  name               = local.iam_anonymize_statements_name
  assume_role_policy = data.aws_iam_policy_document.anonymize_statements_assume_role.json
}

resource "aws_cloudwatch_log_group" "anonymize_statements" {
  name              = "/aws/lambda/${local.lambda_anonymize_statements_name}"
  retention_in_days = var.log_retention_days
}

data "aws_iam_policy_document" "anonymize_statements_policy" {
  statement {
    effect = "Allow"
    actions = [
      "s3:GetObject"
    ]
    resources = ["${aws_s3_bucket.data_landing_zone.arn}/source=*"]
  }
  statement {
    effect = "Allow"
    actions = [
      "s3:PutObject"
    ]
    resources = ["${aws_s3_bucket.data_landing_zone.arn}/anonymized/*"]
  }
  statement {
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents"
    ]
    resources = ["${aws_cloudwatch_log_group.anonymize_statements.arn}:*"]
  }
}

resource "aws_iam_role_policy" "anonymize_statements_policy" {
  name   = local.iam_anonymize_statements_policy
  role   = aws_iam_role.anonymize_statements.name
  policy = data.aws_iam_policy_document.anonymize_statements_policy.json
}

resource "aws_lambda_function" "anonymize_statements" {
  function_name     = local.lambda_anonymize_statements_name
  role              = aws_iam_role.anonymize_statements.arn
  s3_bucket         = aws_s3_object.anonymize_statements_zip.bucket
  s3_key            = aws_s3_object.anonymize_statements_zip.key
  s3_object_version = aws_s3_object.anonymize_statements_zip.version_id
  runtime           = "python3.12"
  architectures     = ["x86_64"]
  handler           = "ingestion.handler.handler"
  memory_size       = 512
  timeout           = 60

  environment {
    variables = {
      CARD_OWNERS = jsonencode(var.card_owners)
    }
  }

  # The code is updated by GitHub Actions.
  lifecycle {
    ignore_changes = [s3_object_version]
  }
}

resource "aws_lambda_permission" "anonymize_statements" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.anonymize_statements.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.data_landing_zone.arn
}

data "aws_iam_policy_document" "load_statements_assume_role" {
  statement {
    effect = "Allow"
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    actions = ["sts:AssumeRole"]
  }
}

resource "aws_iam_role" "load_statements" {
  name               = local.iam_load_statements_name
  assume_role_policy = data.aws_iam_policy_document.load_statements_assume_role.json
}

resource "aws_cloudwatch_log_group" "load_statements" {
  name              = "/aws/lambda/${local.lambda_load_statements_name}"
  retention_in_days = var.log_retention_days
}

data "aws_iam_policy_document" "load_statements_policy" {
  statement {
    effect = "Allow"
    actions = [
      "s3:GetObject"
    ]
    resources = ["${aws_s3_bucket.data_landing_zone.arn}/anonymized/*"]
  }
  statement {
    effect = "Allow"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents"
    ]
    resources = ["${aws_cloudwatch_log_group.load_statements.arn}:*"]
  }
}

resource "aws_iam_role_policy" "load_statements_policy" {
  name   = local.iam_load_statements_policy
  role   = aws_iam_role.load_statements.name
  policy = data.aws_iam_policy_document.load_statements_policy.json
}

resource "aws_lambda_function" "load_statements" {
  function_name     = local.lambda_load_statements_name
  role              = aws_iam_role.load_statements.arn
  s3_bucket         = aws_s3_object.anonymize_statements_zip.bucket
  s3_key            = aws_s3_object.anonymize_statements_zip.key
  s3_object_version = aws_s3_object.anonymize_statements_zip.version_id
  runtime           = "python3.12"
  architectures     = ["x86_64"]
  handler           = "ingestion.load.handler"
  memory_size       = 512
  timeout           = 60

  environment {
    variables = {
      NEON_DATABASE_URL = var.neon_database_url
    }
  }

  # The code is updated by GitHub Actions.
  lifecycle {
    ignore_changes = [s3_object_version]
  }
}

resource "aws_lambda_permission" "load_statements" {
  statement_id  = "AllowExecutionFromS3Bucket"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.load_statements.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.data_landing_zone.arn
}

resource "aws_s3_bucket_notification" "data_landing_zone_notification" {
  bucket = aws_s3_bucket.data_landing_zone.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.anonymize_statements.arn
    events              = ["s3:ObjectCreated:*"]
    # "source=": S3 expects special characters in a filter URL-encoded.
    filter_prefix = "source%3D"
  }

  lambda_function {
    lambda_function_arn = aws_lambda_function.load_statements.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "anonymized/"
  }

  depends_on = [
    aws_lambda_permission.anonymize_statements,
    aws_lambda_permission.load_statements
  ]
}

# Lets GitHub Actions sign in to AWS with short-lived tokens instead of keys.
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_lambda_deploy_assume_role" {
  statement {
    effect = "Allow"
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    actions = ["sts:AssumeRoleWithWebIdentity"]

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    # Only the develop branch of this repository; change it to main together with deploy_lambda.yaml.
    # The numbers are GitHub's permanent ids of the owner and the repository.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:shdrn2402@48353042/family-budget-bot@698203800:ref:refs/heads/develop"]
    }
  }
}

resource "aws_iam_role" "github_lambda_deploy" {
  name               = local.iam_github_lambda_deploy_name
  assume_role_policy = data.aws_iam_policy_document.github_lambda_deploy_assume_role.json
}

data "aws_iam_policy_document" "github_lambda_deploy_policy" {
  statement {
    effect = "Allow"
    actions = [
      "s3:PutObject",
      # Lambda reads the package with the rights of the caller.
      "s3:GetObject",
      "s3:GetObjectVersion"
    ]
    resources = ["${aws_s3_bucket.data_landing_zone.arn}/${aws_s3_object.anonymize_statements_zip.key}"]
  }
  statement {
    effect = "Allow"
    actions = [
      "lambda:UpdateFunctionCode"
    ]
    resources = [
      aws_lambda_function.anonymize_statements.arn,
      aws_lambda_function.load_statements.arn
    ]
  }
}

resource "aws_iam_role_policy" "github_lambda_deploy_policy" {
  name   = local.iam_github_lambda_deploy_policy
  role   = aws_iam_role.github_lambda_deploy.name
  policy = data.aws_iam_policy_document.github_lambda_deploy_policy.json
}
