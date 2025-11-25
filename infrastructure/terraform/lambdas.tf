# Lambda Functions for FPL Optimizer

# Ingest FPL Lambda (ZIP deployment)
resource "aws_lambda_function" "ingest" {
  function_name = "${local.full_prefix}-ingest"
  role          = aws_iam_role.lambda_execution.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  memory_size   = var.ingest_lambda_memory
  timeout       = var.ingest_lambda_timeout

  filename         = "${path.module}/../../backend/lambdas/ingest_fpl/ingest_fpl.zip"
  source_code_hash = fileexists("${path.module}/../../backend/lambdas/ingest_fpl/ingest_fpl.zip") ? filebase64sha256("${path.module}/../../backend/lambdas/ingest_fpl/ingest_fpl.zip") : null

  environment {
    variables = {
      RAW_BUCKET         = aws_s3_bucket.raw.bucket
      FPL_BASE_URL_PARAM = aws_ssm_parameter.fpl_base_url.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.ingest_lambda
  ]

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }
}

# API Lambda (Container deployment)
resource "aws_lambda_function" "api" {
  function_name = "${local.full_prefix}-api"
  role          = aws_iam_role.lambda_execution.arn
  package_type  = "Image"
  memory_size   = var.api_lambda_memory
  timeout       = var.api_lambda_timeout

  image_uri = "${aws_ecr_repository.api.repository_url}:latest"

  environment {
    variables = {
      DDB_TABLE       = aws_dynamodb_table.squads.name
      RAW_BUCKET      = aws_s3_bucket.raw.bucket
      REFINED_BUCKET  = aws_s3_bucket.refined.bucket
      MODELS_BUCKET   = aws_s3_bucket.models.bucket
      AWS_REGION_NAME = local.region
      ENVIRONMENT     = var.environment
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.api_lambda
  ]

  lifecycle {
    ignore_changes = [image_uri]
  }
}

# Optimizer Lambda (Container deployment)
resource "aws_lambda_function" "optimizer" {
  function_name = "${local.full_prefix}-optimizer"
  role          = aws_iam_role.lambda_execution.arn
  package_type  = "Image"
  memory_size   = var.optimizer_lambda_memory
  timeout       = var.optimizer_lambda_timeout

  image_uri = "${aws_ecr_repository.optimizer.repository_url}:latest"

  environment {
    variables = {
      DDB_TABLE      = aws_dynamodb_table.squads.name
      REFINED_BUCKET = aws_s3_bucket.refined.bucket
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.optimizer_lambda
  ]

  lifecycle {
    ignore_changes = [image_uri]
  }
}

# Feature Launcher Lambda (ZIP deployment)
resource "aws_lambda_function" "feature_launcher" {
  function_name = "${local.full_prefix}-feature-launcher"
  role          = aws_iam_role.lambda_execution.arn
  handler       = "handler.lambda_handler"
  runtime       = "python3.12"
  memory_size   = 256
  timeout       = 60

  filename         = "${path.module}/../../backend/lambdas/sm_feature_launcher/sm_feature_launcher.zip"
  source_code_hash = fileexists("${path.module}/../../backend/lambdas/sm_feature_launcher/sm_feature_launcher.zip") ? filebase64sha256("${path.module}/../../backend/lambdas/sm_feature_launcher/sm_feature_launcher.zip") : null

  environment {
    variables = {
      SAGEMAKER_EXEC_ROLE_ARN = aws_iam_role.sagemaker_execution.arn
      PROCESS_IMAGE_URI       = "763104351884.dkr.ecr.${local.region}.amazonaws.com/pytorch-inference:2.0.0-cpu-py310"
      FEATURE_SCRIPT_S3       = "s3://${aws_s3_bucket.refined.bucket}/scripts/feature_and_join.py"
      FEATURE_OUT_PREFIX      = "s3://${aws_s3_bucket.refined.bucket}/features/"
    }
  }

  lifecycle {
    ignore_changes = [filename, source_code_hash]
  }
}

# Lambda Function URLs (for development/testing)
resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"

  cors {
    allow_credentials = true
    allow_origins     = ["*"]
    allow_methods     = ["*"]
    allow_headers     = ["*"]
    max_age           = 86400
  }
}

