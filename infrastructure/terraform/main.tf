# FPL Optimizer Infrastructure
# Main Terraform configuration

terraform {
  required_version = ">= 1.7"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Uncomment and configure for remote state
  # backend "s3" {
  #   bucket         = "your-terraform-state-bucket"
  #   key            = "fpl-optimizer/terraform.tfstate"
  #   region         = "us-east-1"
  #   dynamodb_table = "terraform-locks"
  #   encrypt        = true
  # }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "fpl-optimizer"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

# Data sources
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

# Local variables
locals {
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.name
  prefix      = "fpl-optimizer"
  full_prefix = "${local.prefix}-${var.environment}"
}

# SSM Parameter for FPL Base URL
resource "aws_ssm_parameter" "fpl_base_url" {
  name  = "/${local.prefix}/fpl_base_url"
  type  = "String"
  value = "https://fantasy.premierleague.com/api"
}

# S3 Buckets
resource "aws_s3_bucket" "raw" {
  bucket = "${local.full_prefix}-raw-${var.account_suffix}"
}

resource "aws_s3_bucket_versioning" "raw" {
  bucket = aws_s3_bucket.raw.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "refined" {
  bucket = "${local.full_prefix}-refined-${var.account_suffix}"
}

resource "aws_s3_bucket_versioning" "refined" {
  bucket = aws_s3_bucket.refined.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "models" {
  bucket = "${local.full_prefix}-models-${var.account_suffix}"
}

resource "aws_s3_bucket_versioning" "models" {
  bucket = aws_s3_bucket.models.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket" "batch" {
  bucket = "${local.full_prefix}-batch-${var.account_suffix}"
}

# DynamoDB Table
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
}

# ECR Repositories
resource "aws_ecr_repository" "api" {
  name                 = "${local.prefix}-api"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_ecr_repository" "optimizer" {
  name                 = "${local.prefix}-optimize"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

# CloudWatch Log Groups
resource "aws_cloudwatch_log_group" "api_lambda" {
  name              = "/aws/lambda/${local.full_prefix}-api"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "ingest_lambda" {
  name              = "/aws/lambda/${local.full_prefix}-ingest"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "optimizer_lambda" {
  name              = "/aws/lambda/${local.full_prefix}-optimizer"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "step_functions" {
  name              = "/aws/vendedlogs/states/${local.full_prefix}-pipeline"
  retention_in_days = 14
}

# SNS Topic for Alerts
resource "aws_sns_topic" "alerts" {
  name = "${local.full_prefix}-alerts"
}

resource "aws_sns_topic_subscription" "email_alert" {
  count     = var.alert_email != "" ? 1 : 0
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

