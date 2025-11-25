# FPL Optimizer - Production SageMaker Configuration

# =============================================================================
# SageMaker IAM Role
# =============================================================================
resource "aws_iam_role" "sagemaker_execution" {
  name = "${local.full_prefix}-sagemaker-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "sagemaker.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Environment = local.environment
  }
}

resource "aws_iam_role_policy_attachment" "sagemaker_full_access" {
  role       = aws_iam_role.sagemaker_execution.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSageMakerFullAccess"
}

resource "aws_iam_role_policy" "sagemaker_s3_access" {
  name = "${local.full_prefix}-sagemaker-s3-access"
  role = aws_iam_role.sagemaker_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket",
          "s3:DeleteObject"
        ]
        Resource = [
          aws_s3_bucket.raw.arn,
          "${aws_s3_bucket.raw.arn}/*",
          aws_s3_bucket.refined.arn,
          "${aws_s3_bucket.refined.arn}/*",
          aws_s3_bucket.models.arn,
          "${aws_s3_bucket.models.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage",
          "ecr:BatchCheckLayerAvailability"
        ]
        Resource = [
          aws_ecr_repository.training.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = [
          "${aws_cloudwatch_log_group.training.arn}:*"
        ]
      }
    ]
  })
}

# =============================================================================
# Step Functions for ML Pipeline Orchestration
# =============================================================================
resource "aws_iam_role" "stepfunctions_execution" {
  name = "${local.full_prefix}-stepfunctions-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "states.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Environment = local.environment
  }
}

resource "aws_iam_role_policy" "stepfunctions_permissions" {
  name = "${local.full_prefix}-stepfunctions-permissions"
  role = aws_iam_role.stepfunctions_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "lambda:InvokeFunction"
        ]
        Resource = [
          aws_lambda_function.ingest.arn,
          aws_lambda_function.optimizer.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "sagemaker:CreateProcessingJob",
          "sagemaker:DescribeProcessingJob",
          "sagemaker:StopProcessingJob",
          "sagemaker:CreateTrainingJob",
          "sagemaker:DescribeTrainingJob",
          "sagemaker:StopTrainingJob",
          "sagemaker:CreateTransformJob",
          "sagemaker:DescribeTransformJob",
          "sagemaker:StopTransformJob"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "iam:PassRole"
        ]
        Resource = [
          aws_iam_role.sagemaker_execution.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogDelivery",
          "logs:GetLogDelivery",
          "logs:UpdateLogDelivery",
          "logs:DeleteLogDelivery",
          "logs:ListLogDeliveries",
          "logs:PutResourcePolicy",
          "logs:DescribeResourcePolicies",
          "logs:DescribeLogGroups"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "sns:Publish"
        ]
        Resource = [
          aws_sns_topic.alerts.arn
        ]
      }
    ]
  })
}

# =============================================================================
# Training Pipeline State Machine
# =============================================================================
resource "aws_sfn_state_machine" "training_pipeline" {
  name     = "${local.full_prefix}-training-pipeline"
  role_arn = aws_iam_role.stepfunctions_execution.arn

  definition = jsonencode({
    Comment = "FPL Optimizer ML Training Pipeline"
    StartAt = "IngestData"
    States = {
      IngestData = {
        Type     = "Task"
        Resource = aws_lambda_function.ingest.arn
        Next     = "FeatureEngineering"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      FeatureEngineering = {
        Type     = "Task"
        Resource = "arn:aws:states:::sagemaker:createProcessingJob.sync"
        Parameters = {
          ProcessingJobName.$  = "States.Format('fpl-features-{}', $$.Execution.Name)"
          RoleArn              = aws_iam_role.sagemaker_execution.arn
          ProcessingResources = {
            ClusterConfig = {
              InstanceCount = 1
              InstanceType  = "ml.m5.large"
              VolumeSizeInGB = 30
            }
          }
          AppSpecification = {
            ImageUri = "${aws_ecr_repository.training.repository_url}:latest"
          }
          ProcessingInputs = [{
            InputName = "raw-data"
            S3Input = {
              S3Uri           = "s3://${aws_s3_bucket.raw.bucket}/latest/"
              LocalPath       = "/opt/ml/processing/input"
              S3DataType      = "S3Prefix"
              S3InputMode     = "File"
            }
          }]
          ProcessingOutputConfig = {
            Outputs = [{
              OutputName = "features"
              S3Output = {
                S3Uri           = "s3://${aws_s3_bucket.refined.bucket}/features/"
                LocalPath       = "/opt/ml/processing/output"
                S3UploadMode    = "EndOfJob"
              }
            }]
          }
        }
        Next = "TrainXPtsModel"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      TrainXPtsModel = {
        Type     = "Task"
        Resource = "arn:aws:states:::sagemaker:createTrainingJob.sync"
        Parameters = {
          TrainingJobName.$  = "States.Format('fpl-xpts-{}', $$.Execution.Name)"
          RoleArn            = aws_iam_role.sagemaker_execution.arn
          AlgorithmSpecification = {
            TrainingImage     = "${aws_ecr_repository.training.repository_url}:latest"
            TrainingInputMode = "File"
          }
          ResourceConfig = {
            InstanceCount  = 1
            InstanceType   = var.sagemaker_instance_type
            VolumeSizeInGB = 50
          }
          EnableManagedSpotTraining = var.use_spot_instances
          StoppingCondition = {
            MaxRuntimeInSeconds = 3600
            MaxWaitTimeInSeconds = var.spot_max_wait_time
          }
          InputDataConfig = [{
            ChannelName     = "training"
            DataSource = {
              S3DataSource = {
                S3DataType             = "S3Prefix"
                S3Uri                  = "s3://${aws_s3_bucket.refined.bucket}/features/"
                S3DataDistributionType = "FullyReplicated"
              }
            }
          }]
          OutputDataConfig = {
            S3OutputPath = "s3://${aws_s3_bucket.models.bucket}/xpts/"
          }
          HyperParameters = {
            model_type     = "xgboost"
            epochs         = "100"
            early_stopping = "10"
          }
        }
        Next = "TrainMinutesModel"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      TrainMinutesModel = {
        Type     = "Task"
        Resource = "arn:aws:states:::sagemaker:createTrainingJob.sync"
        Parameters = {
          TrainingJobName.$  = "States.Format('fpl-minutes-{}', $$.Execution.Name)"
          RoleArn            = aws_iam_role.sagemaker_execution.arn
          AlgorithmSpecification = {
            TrainingImage     = "${aws_ecr_repository.training.repository_url}:latest"
            TrainingInputMode = "File"
          }
          ResourceConfig = {
            InstanceCount  = 1
            InstanceType   = var.sagemaker_instance_type
            VolumeSizeInGB = 50
          }
          EnableManagedSpotTraining = var.use_spot_instances
          StoppingCondition = {
            MaxRuntimeInSeconds = 3600
          }
          InputDataConfig = [{
            ChannelName     = "training"
            DataSource = {
              S3DataSource = {
                S3DataType             = "S3Prefix"
                S3Uri                  = "s3://${aws_s3_bucket.refined.bucket}/features/"
                S3DataDistributionType = "FullyReplicated"
              }
            }
          }]
          OutputDataConfig = {
            S3OutputPath = "s3://${aws_s3_bucket.models.bucket}/minutes/"
          }
          HyperParameters = {
            model_type = "xgboost"
            epochs     = "100"
          }
        }
        Next = "NotifySuccess"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      NotifySuccess = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message  = "FPL Optimizer training pipeline completed successfully!"
          Subject  = "FPL Training Pipeline - Success"
        }
        End = true
      }
      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message.$  = "States.Format('Training pipeline failed: {}', $.Error)"
          Subject  = "FPL Training Pipeline - FAILED"
        }
        End = true
      }
    }
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.training.arn}:*"
    include_execution_data = true
    level                  = "ALL"
  }

  tags = {
    Environment = local.environment
  }
}

# =============================================================================
# Scoring Pipeline State Machine
# =============================================================================
resource "aws_sfn_state_machine" "scoring_pipeline" {
  name     = "${local.full_prefix}-scoring-pipeline"
  role_arn = aws_iam_role.stepfunctions_execution.arn

  definition = jsonencode({
    Comment = "FPL Optimizer Daily Scoring Pipeline"
    StartAt = "IngestData"
    States = {
      IngestData = {
        Type     = "Task"
        Resource = aws_lambda_function.ingest.arn
        Next     = "BatchInference"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      BatchInference = {
        Type     = "Task"
        Resource = "arn:aws:states:::sagemaker:createTransformJob.sync"
        Parameters = {
          TransformJobName.$ = "States.Format('fpl-inference-{}', $$.Execution.Name)"
          ModelName          = "${local.full_prefix}-xpts-model"
          TransformInput = {
            DataSource = {
              S3DataSource = {
                S3DataType = "S3Prefix"
                S3Uri      = "s3://${aws_s3_bucket.refined.bucket}/features/latest/"
              }
            }
            ContentType = "text/csv"
          }
          TransformOutput = {
            S3OutputPath = "s3://${aws_s3_bucket.batch.bucket}/predictions/"
          }
          TransformResources = {
            InstanceCount = 1
            InstanceType  = "ml.m5.large"
          }
        }
        Next = "RunOptimization"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      RunOptimization = {
        Type     = "Task"
        Resource = aws_lambda_function.optimizer.arn
        Parameters = {
          bucket       = aws_s3_bucket.batch.bucket
          key          = "predictions/latest.parquet"
          horizon      = 6
          discount     = 0.92
        }
        Next = "NotifySuccess"
        Catch = [{
          ErrorEquals = ["States.ALL"]
          Next        = "NotifyFailure"
        }]
      }
      NotifySuccess = {
        Type = "Succeed"
      }
      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message.$  = "States.Format('Scoring pipeline failed: {}', $.Error)"
          Subject  = "FPL Scoring Pipeline - FAILED"
        }
        End = true
      }
    }
  })

  tags = {
    Environment = local.environment
  }
}

# =============================================================================
# EventBridge Schedules
# =============================================================================
resource "aws_cloudwatch_event_rule" "training_schedule" {
  name                = "${local.full_prefix}-training-schedule"
  description         = "Trigger weekly training pipeline"
  schedule_expression = var.training_schedule

  tags = {
    Environment = local.environment
  }
}

resource "aws_cloudwatch_event_target" "training_pipeline" {
  rule      = aws_cloudwatch_event_rule.training_schedule.name
  target_id = "TrainingPipeline"
  arn       = aws_sfn_state_machine.training_pipeline.arn
  role_arn  = aws_iam_role.eventbridge_stepfunctions.arn
}

resource "aws_cloudwatch_event_rule" "scoring_schedule" {
  name                = "${local.full_prefix}-scoring-schedule"
  description         = "Trigger daily scoring pipeline"
  schedule_expression = var.scoring_schedule

  tags = {
    Environment = local.environment
  }
}

resource "aws_cloudwatch_event_target" "scoring_pipeline" {
  rule      = aws_cloudwatch_event_rule.scoring_schedule.name
  target_id = "ScoringPipeline"
  arn       = aws_sfn_state_machine.scoring_pipeline.arn
  role_arn  = aws_iam_role.eventbridge_stepfunctions.arn
}

resource "aws_iam_role" "eventbridge_stepfunctions" {
  name = "${local.full_prefix}-eventbridge-sfn"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "events.amazonaws.com"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "eventbridge_stepfunctions" {
  name = "${local.full_prefix}-eventbridge-sfn"
  role = aws_iam_role.eventbridge_stepfunctions.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = "states:StartExecution"
        Resource = [
          aws_sfn_state_machine.training_pipeline.arn,
          aws_sfn_state_machine.scoring_pipeline.arn
        ]
      }
    ]
  })
}

# =============================================================================
# Outputs
# =============================================================================
output "training_pipeline_arn" {
  value = aws_sfn_state_machine.training_pipeline.arn
}

output "scoring_pipeline_arn" {
  value = aws_sfn_state_machine.scoring_pipeline.arn
}

output "sagemaker_role_arn" {
  value = aws_iam_role.sagemaker_execution.arn
}

