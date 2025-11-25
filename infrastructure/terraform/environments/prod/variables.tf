# FPL Optimizer - Production Environment Variables

variable "aws_region" {
  description = "AWS region for production resources"
  type        = string
  default     = "us-east-1"
}

variable "alert_email" {
  description = "Email address for production alerts"
  type        = string
  default     = ""
}

# Lambda Configuration
variable "api_lambda_memory" {
  description = "Memory size for API Lambda (MB)"
  type        = number
  default     = 1024  # More memory for production
}

variable "api_lambda_timeout" {
  description = "Timeout for API Lambda (seconds)"
  type        = number
  default     = 30
}

variable "optimizer_lambda_memory" {
  description = "Memory size for Optimizer Lambda (MB)"
  type        = number
  default     = 2048  # Optimization needs more memory
}

variable "optimizer_lambda_timeout" {
  description = "Timeout for Optimizer Lambda (seconds)"
  type        = number
  default     = 300
}

# SageMaker Configuration
variable "sagemaker_instance_type" {
  description = "Instance type for SageMaker training"
  type        = string
  default     = "ml.m5.xlarge"
}

variable "use_spot_instances" {
  description = "Use spot instances for SageMaker training"
  type        = bool
  default     = true
}

variable "spot_max_wait_time" {
  description = "Max wait time for spot instances (seconds)"
  type        = number
  default     = 3600  # 1 hour
}

# API Gateway Configuration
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

# Schedules
variable "scoring_schedule" {
  description = "Cron expression for scoring pipeline (UTC)"
  type        = string
  default     = "cron(0 12 * * ? *)"  # Daily at noon UTC
}

variable "training_schedule" {
  description = "Cron expression for training pipeline (UTC)"
  type        = string
  default     = "cron(0 6 ? * MON *)"  # Weekly on Monday at 6am UTC
}

# Cost optimization
variable "enable_savings_plan" {
  description = "Enable SageMaker Savings Plans"
  type        = bool
  default     = true
}

variable "reserved_concurrency" {
  description = "Reserved concurrency for Lambda functions"
  type        = number
  default     = 10
}

