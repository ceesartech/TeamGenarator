# FPL Optimizer - Production Environment (AWS)
# This is the production deployment configuration
#
# Prerequisites:
# 1. AWS account dedicated for production workloads
# 2. S3 bucket for Terraform state
# 3. DynamoDB table for state locking
# 4. IAM user/role with appropriate permissions
#
# Deploy:
#   cd infrastructure/terraform/environments/prod
#   terraform init
#   terraform plan -var-file="terraform.tfvars"
#   terraform apply -var-file="terraform.tfvars"

terraform {
  required_version = ">= 1.7"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Production state stored in S3 with DynamoDB locking
  backend "s3" {
    bucket         = "fpl-optimizer-terraform-state"
    key            = "prod/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "fpl-optimizer-terraform-locks"
    encrypt        = true
  }
}

# =============================================================================
# Provider Configuration
# =============================================================================
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "fpl-optimizer"
      Environment = "prod"
      ManagedBy   = "terraform"
      CostCenter  = "fpl-optimizer-prod"
    }
  }
}

# =============================================================================
# Data Sources
# =============================================================================
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# =============================================================================
# Local Variables
# =============================================================================
locals {
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.name
  prefix      = "fpl-optimizer"
  environment = "prod"
  full_prefix = "${local.prefix}-${local.environment}"
}

# =============================================================================
# VPC Configuration
# =============================================================================
module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 5.0"

  name = "${local.full_prefix}-vpc"
  cidr = "10.0.0.0/16"

  azs             = ["${var.aws_region}a", "${var.aws_region}b", "${var.aws_region}c"]
  private_subnets = ["10.0.1.0/24", "10.0.2.0/24", "10.0.3.0/24"]
  public_subnets  = ["10.0.101.0/24", "10.0.102.0/24", "10.0.103.0/24"]

  enable_nat_gateway     = true
  single_nat_gateway     = false  # Multi-AZ for production
  enable_dns_hostnames   = true
  enable_dns_support     = true

  # VPC endpoints for AWS services (cost optimization)
  enable_s3_endpoint       = true
  enable_dynamodb_endpoint = true

  tags = {
    Environment = local.environment
  }
}

# =============================================================================
# S3 Buckets
# =============================================================================
resource "aws_s3_bucket" "raw" {
  bucket = "${local.full_prefix}-raw-${local.account_id}"

  tags = {
    Name        = "${local.full_prefix}-raw"
    Environment = local.environment
  }
}

resource "aws_s3_bucket_versioning" "raw" {
  bucket = aws_s3_bucket.raw.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "raw" {
  bucket = aws_s3_bucket.raw.id

  rule {
    id     = "archive-old-data"
    status = "Enabled"

    transition {
      days          = 90
      storage_class = "STANDARD_IA"
    }

    transition {
      days          = 365
      storage_class = "GLACIER"
    }
  }
}

resource "aws_s3_bucket" "refined" {
  bucket = "${local.full_prefix}-refined-${local.account_id}"
}

resource "aws_s3_bucket_versioning" "refined" {
  bucket = aws_s3_bucket.refined.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "models" {
  bucket = "${local.full_prefix}-models-${local.account_id}"
}

resource "aws_s3_bucket_versioning" "models" {
  bucket = aws_s3_bucket.models.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "batch" {
  bucket = "${local.full_prefix}-batch-${local.account_id}"
}

# =============================================================================
# DynamoDB Tables
# =============================================================================
resource "aws_dynamodb_table" "squads" {
  name         = "${local.full_prefix}-squads"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  # Global table replication (optional, for multi-region)
  # replica {
  #   region_name = "eu-west-1"
  # }

  tags = {
    Name        = "${local.full_prefix}-squads"
    Environment = local.environment
  }
}

# =============================================================================
# Secrets Manager
# =============================================================================
resource "aws_secretsmanager_secret" "fpl_credentials" {
  name = "${local.prefix}/prod/fpl-credentials"

  tags = {
    Environment = local.environment
  }
}

# Note: Secret value should be set manually or via CI/CD
# Structure: {"email": "...", "password": "...", "team_id": "..."}

# =============================================================================
# ECR Repositories
# =============================================================================
resource "aws_ecr_repository" "api" {
  name                 = "${local.prefix}-api"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = {
    Environment = local.environment
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  repository = aws_ecr_repository.api.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep last 10 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

resource "aws_ecr_repository" "optimizer" {
  name                 = "${local.prefix}-optimize"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_repository" "training" {
  name                 = "${local.prefix}-training"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

# =============================================================================
# CloudWatch Log Groups
# =============================================================================
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.full_prefix}-api"
  retention_in_days = 30

  tags = {
    Environment = local.environment
  }
}

resource "aws_cloudwatch_log_group" "optimizer" {
  name              = "/aws/lambda/${local.full_prefix}-optimizer"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "training" {
  name              = "/aws/sagemaker/${local.full_prefix}-training"
  retention_in_days = 30
}

# =============================================================================
# SNS Topics
# =============================================================================
resource "aws_sns_topic" "alerts" {
  name = "${local.full_prefix}-alerts"

  tags = {
    Environment = local.environment
  }
}

resource "aws_sns_topic_subscription" "alerts_email" {
  count     = var.alert_email != "" ? 1 : 0
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

# =============================================================================
# CloudWatch Alarms
# =============================================================================
resource "aws_cloudwatch_metric_alarm" "api_errors" {
  alarm_name          = "${local.full_prefix}-api-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  alarm_description   = "API Lambda error rate is high"
  alarm_actions       = [aws_sns_topic.alerts.arn]

  dimensions = {
    FunctionName = "${local.full_prefix}-api"
  }
}

# =============================================================================
# Outputs
# =============================================================================
output "vpc_id" {
  value = module.vpc.vpc_id
}

output "api_ecr_repository" {
  value = aws_ecr_repository.api.repository_url
}

output "optimizer_ecr_repository" {
  value = aws_ecr_repository.optimizer.repository_url
}

output "raw_bucket" {
  value = aws_s3_bucket.raw.bucket
}

output "models_bucket" {
  value = aws_s3_bucket.models.bucket
}

output "dynamodb_table" {
  value = aws_dynamodb_table.squads.name
}

output "secrets_arn" {
  value = aws_secretsmanager_secret.fpl_credentials.arn
}

