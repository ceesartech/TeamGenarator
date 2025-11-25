# FPL Optimizer Infrastructure Variables

variable "aws_region" {
  description = "AWS region for resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"
}

variable "account_suffix" {
  description = "Unique suffix for S3 buckets and resources"
  type        = string
}

variable "alert_email" {
  description = "Email address for SNS alerts"
  type        = string
  default     = ""
}

# Lambda Configuration
variable "api_lambda_memory" {
  description = "Memory size for API Lambda (MB)"
  type        = number
  default     = 512
}

variable "api_lambda_timeout" {
  description = "Timeout for API Lambda (seconds)"
  type        = number
  default     = 30
}

variable "optimizer_lambda_memory" {
  description = "Memory size for Optimizer Lambda (MB)"
  type        = number
  default     = 1024
}

variable "optimizer_lambda_timeout" {
  description = "Timeout for Optimizer Lambda (seconds)"
  type        = number
  default     = 300
}

variable "ingest_lambda_memory" {
  description = "Memory size for Ingest Lambda (MB)"
  type        = number
  default     = 256
}

variable "ingest_lambda_timeout" {
  description = "Timeout for Ingest Lambda (seconds)"
  type        = number
  default     = 60
}

# SageMaker Configuration
variable "sagemaker_instance_type" {
  description = "Instance type for SageMaker training"
  type        = string
  default     = "ml.m5.large"
}

variable "sagemaker_processing_instance_type" {
  description = "Instance type for SageMaker processing"
  type        = string
  default     = "ml.m5.large"
}

# API Gateway
variable "api_stage_name" {
  description = "API Gateway stage name"
  type        = string
  default     = "v1"
}

variable "api_throttle_rate_limit" {
  description = "API throttle rate limit (requests per second)"
  type        = number
  default     = 100
}

variable "api_throttle_burst_limit" {
  description = "API throttle burst limit"
  type        = number
  default     = 200
}

# EventBridge Schedule
variable "scoring_schedule" {
  description = "Cron expression for scoring pipeline (UTC)"
  type        = string
  default     = "cron(0 12 * * ? *)" # Daily at noon UTC
}

variable "training_schedule" {
  description = "Cron expression for training pipeline (UTC)"
  type        = string
  default     = "cron(0 6 ? * MON *)" # Weekly on Monday at 6am UTC
}

# Tags
variable "additional_tags" {
  description = "Additional tags to apply to resources"
  type        = map(string)
  default     = {}
}

