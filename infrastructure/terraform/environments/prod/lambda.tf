# FPL Optimizer - Production Lambda Configuration

# =============================================================================
# IAM Roles
# =============================================================================
resource "aws_iam_role" "lambda_execution" {
  name = "${local.full_prefix}-lambda-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Environment = local.environment
  }
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy_attachment" "lambda_vpc" {
  role       = aws_iam_role.lambda_execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_permissions" {
  name = "${local.full_prefix}-lambda-permissions"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          aws_s3_bucket.raw.arn,
          "${aws_s3_bucket.raw.arn}/*",
          aws_s3_bucket.refined.arn,
          "${aws_s3_bucket.refined.arn}/*",
          aws_s3_bucket.models.arn,
          "${aws_s3_bucket.models.arn}/*",
          aws_s3_bucket.batch.arn,
          "${aws_s3_bucket.batch.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan"
        ]
        Resource = [
          aws_dynamodb_table.squads.arn,
          "${aws_dynamodb_table.squads.arn}/index/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = [
          aws_secretsmanager_secret.fpl_credentials.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
          "ssm:GetParameters"
        ]
        Resource = [
          "arn:aws:ssm:${local.region}:${local.account_id}:parameter/${local.prefix}/*"
        ]
      }
    ]
  })
}

# =============================================================================
# API Lambda
# =============================================================================
resource "aws_lambda_function" "api" {
  function_name = "${local.full_prefix}-api"
  role          = aws_iam_role.lambda_execution.arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.api.repository_url}:latest"
  memory_size   = var.api_lambda_memory
  timeout       = var.api_lambda_timeout

  reserved_concurrent_executions = var.reserved_concurrency

  vpc_config {
    subnet_ids         = module.vpc.private_subnets
    security_group_ids = [aws_security_group.lambda.id]
  }

  environment {
    variables = {
      ENV                    = "prod"
      LOG_LEVEL              = "INFO"
      LOG_FORMAT             = "json"
      DB_TYPE                = "dynamodb"
      DB_DYNAMODB_TABLE      = aws_dynamodb_table.squads.name
      STORAGE_TYPE           = "s3"
      STORAGE_RAW_BUCKET     = aws_s3_bucket.raw.bucket
      STORAGE_REFINED_BUCKET = aws_s3_bucket.refined.bucket
      STORAGE_MODELS_BUCKET  = aws_s3_bucket.models.bucket
      SECRETS_PREFIX         = "/${local.prefix}/prod"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.api
  ]

  tags = {
    Environment = local.environment
  }
}

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = "NONE"

  cors {
    allow_origins     = ["*"]  # Configure appropriately for production
    allow_methods     = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_headers     = ["*"]
    allow_credentials = true
    max_age           = 300
  }
}

# =============================================================================
# Optimizer Lambda
# =============================================================================
resource "aws_lambda_function" "optimizer" {
  function_name = "${local.full_prefix}-optimizer"
  role          = aws_iam_role.lambda_execution.arn
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.optimizer.repository_url}:latest"
  memory_size   = var.optimizer_lambda_memory
  timeout       = var.optimizer_lambda_timeout

  vpc_config {
    subnet_ids         = module.vpc.private_subnets
    security_group_ids = [aws_security_group.lambda.id]
  }

  environment {
    variables = {
      ENV                    = "prod"
      STORAGE_TYPE           = "s3"
      STORAGE_REFINED_BUCKET = aws_s3_bucket.refined.bucket
      DB_DYNAMODB_TABLE      = aws_dynamodb_table.squads.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.optimizer
  ]

  tags = {
    Environment = local.environment
  }
}

# =============================================================================
# Ingest Lambda
# =============================================================================
resource "aws_lambda_function" "ingest" {
  function_name = "${local.full_prefix}-ingest"
  role          = aws_iam_role.lambda_execution.arn
  runtime       = "python3.12"
  handler       = "handler.handler"
  memory_size   = 256
  timeout       = 60

  filename         = "${path.module}/../../../../backend/lambdas/ingest_fpl/ingest.zip"
  source_code_hash = filebase64sha256("${path.module}/../../../../backend/lambdas/ingest_fpl/ingest.zip")

  environment {
    variables = {
      ENV                = "prod"
      STORAGE_RAW_BUCKET = aws_s3_bucket.raw.bucket
    }
  }

  tags = {
    Environment = local.environment
  }
}

# =============================================================================
# Security Group for Lambda
# =============================================================================
resource "aws_security_group" "lambda" {
  name        = "${local.full_prefix}-lambda-sg"
  description = "Security group for Lambda functions"
  vpc_id      = module.vpc.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name        = "${local.full_prefix}-lambda-sg"
    Environment = local.environment
  }
}

# =============================================================================
# Outputs
# =============================================================================
output "api_lambda_arn" {
  value = aws_lambda_function.api.arn
}

output "api_function_url" {
  value = aws_lambda_function_url.api.function_url
}

output "optimizer_lambda_arn" {
  value = aws_lambda_function.optimizer.arn
}

