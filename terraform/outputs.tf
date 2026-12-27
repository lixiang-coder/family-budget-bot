output "loader_access_key_id" {
  description = "AWS Access Key ID for data ingestion"
  value       = aws_iam_access_key.data_loader_keys.id
}

output "loader_secret_access_key" {
  description = "AWS Secret Access Key for data ingestion"
  value       = aws_iam_access_key.data_loader_keys.secret
  sensitive   = true
}

output "s3_bucket_name" {
  description = "S3 bucket name for data landing zone"
  value       = aws_s3_bucket.data_landing_zone.bucket
}

output "github_lambda_deploy_role_arn" {
  description = "Role for the AWS_LAMBDA_DEPLOY_ROLE_ARN secret of the GitHub repository"
  value       = aws_iam_role.github_lambda_deploy.arn
  sensitive   = true
}
