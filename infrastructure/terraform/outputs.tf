# Terraform Outputs for FPL Optimizer

output "api_endpoint" {
  description = "API Gateway endpoint URL"
  value       = aws_apigatewayv2_stage.main.invoke_url
}

output "api_function_url" {
  description = "Lambda Function URL (for development)"
  value       = aws_lambda_function_url.api.function_url
}

output "raw_bucket" {
  description = "S3 bucket for raw FPL data"
  value       = aws_s3_bucket.raw.bucket
}

output "refined_bucket" {
  description = "S3 bucket for refined data and features"
  value       = aws_s3_bucket.refined.bucket
}

output "models_bucket" {
  description = "S3 bucket for ML models"
  value       = aws_s3_bucket.models.bucket
}

output "batch_bucket" {
  description = "S3 bucket for SageMaker batch outputs"
  value       = aws_s3_bucket.batch.bucket
}

output "dynamodb_table" {
  description = "DynamoDB table for squads"
  value       = aws_dynamodb_table.squads.name
}

output "ecr_api_repository" {
  description = "ECR repository URL for API Lambda"
  value       = aws_ecr_repository.api.repository_url
}

output "ecr_optimizer_repository" {
  description = "ECR repository URL for Optimizer Lambda"
  value       = aws_ecr_repository.optimizer.repository_url
}

output "sns_alerts_topic" {
  description = "SNS topic ARN for alerts"
  value       = aws_sns_topic.alerts.arn
}

output "scoring_pipeline_arn" {
  description = "Scoring pipeline Step Function ARN"
  value       = aws_sfn_state_machine.scoring_pipeline.arn
}

output "training_pipeline_arn" {
  description = "Training pipeline Step Function ARN"
  value       = aws_sfn_state_machine.training_pipeline.arn
}

output "sagemaker_role_arn" {
  description = "SageMaker execution role ARN"
  value       = aws_iam_role.sagemaker_execution.arn
}

output "lambda_role_arn" {
  description = "Lambda execution role ARN"
  value       = aws_iam_role.lambda_execution.arn
}

