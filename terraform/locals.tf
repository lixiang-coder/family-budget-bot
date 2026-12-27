locals {
  s3_landing_bucket_name           = "${var.project_name}-landing-zone-${var.environment}"
  iam_data_loader_name             = "${var.project_name}-data-loader-${var.environment}"
  iam_data_loader_policy           = "${var.project_name}-data-loader-policy-${var.environment}"
  iam_anonymize_statements_name    = "${var.project_name}-anonymize-statements-${var.environment}"
  iam_anonymize_statements_policy  = "${var.project_name}-anonymize-statements-policy-${var.environment}"
  lambda_anonymize_statements_name = "${var.project_name}-anonymize-statements-${var.environment}"

  iam_load_statements_name    = "${var.project_name}-load-statements-${var.environment}"
  iam_load_statements_policy  = "${var.project_name}-load-statements-policy-${var.environment}"
  lambda_load_statements_name = "${var.project_name}-load-statements-${var.environment}"

  iam_github_lambda_deploy_name   = "${var.project_name}-github-lambda-deploy-${var.environment}"
  iam_github_lambda_deploy_policy = "${var.project_name}-github-lambda-deploy-policy-${var.environment}"

  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}
