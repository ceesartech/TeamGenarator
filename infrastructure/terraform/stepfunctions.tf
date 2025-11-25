# Step Functions for FPL Optimizer Pipelines

# Scoring Pipeline State Machine
resource "aws_sfn_state_machine" "scoring_pipeline" {
  name     = "${local.full_prefix}-scoring-pipeline"
  role_arn = aws_iam_role.step_functions.arn

  definition = jsonencode({
    Comment = "FPL Optimizer Scoring Pipeline"
    StartAt = "IngestFPL"
    States = {
      IngestFPL = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.ingest.arn
          Payload = {
            "source" = "scoring_pipeline"
          }
        }
        ResultPath = "$.ingest_result"
        Next       = "LaunchFeatureProcessing"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            Next        = "NotifyFailure"
          }
        ]
      }
      LaunchFeatureProcessing = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.feature_launcher.arn
          Payload = {
            "bootstrap_key.$" = "$.ingest_result.Payload.objects.bootstrap-static/.key"
            "fixtures_key.$"  = "$.ingest_result.Payload.objects.fixtures.key"
            "H"               = 6
          }
        }
        ResultPath = "$.feature_result"
        Next       = "WaitForProcessing"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            Next        = "NotifyFailure"
          }
        ]
      }
      WaitForProcessing = {
        Type    = "Wait"
        Seconds = 300
        Next    = "RunOptimizer"
      }
      RunOptimizer = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.optimizer.arn
          Payload = {
            "xpts_s3.$" = "$.feature_result.Payload.features_s3"
            "game_week" = 1
            "variant"   = "scheduled"
            "budget"    = 100.0
            "horizon"   = 6
            "discount"  = 0.92
          }
        }
        ResultPath = "$.optimizer_result"
        Next       = "NotifySuccess"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            Next        = "NotifyFailure"
          }
        ]
      }
      NotifySuccess = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message = {
            "status"  = "SUCCESS"
            "message" = "FPL Scoring Pipeline completed successfully"
          }
          Subject = "FPL Optimizer - Scoring Pipeline Success"
        }
        End = true
      }
      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message = {
            "status"  = "FAILED"
            "message" = "FPL Scoring Pipeline failed"
          }
          Subject = "FPL Optimizer - Scoring Pipeline FAILED"
        }
        End = true
      }
    }
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.step_functions.arn}:*"
    include_execution_data = true
    level                  = "ERROR"
  }
}

# Training Pipeline State Machine
resource "aws_sfn_state_machine" "training_pipeline" {
  name     = "${local.full_prefix}-training-pipeline"
  role_arn = aws_iam_role.step_functions.arn

  definition = jsonencode({
    Comment = "FPL Optimizer Training Pipeline"
    StartAt = "IngestHistoricalData"
    States = {
      IngestHistoricalData = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = aws_lambda_function.ingest.arn
          Payload = {
            "source"     = "training_pipeline"
            "historical" = true
          }
        }
        ResultPath = "$.ingest_result"
        Next       = "LaunchTraining"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            Next        = "NotifyFailure"
          }
        ]
      }
      LaunchTraining = {
        Type     = "Task"
        Resource = "arn:aws:states:::sagemaker:createTrainingJob.sync"
        Parameters = {
          TrainingJobName.$    = "States.Format('fpl-xpts-{}', $$.Execution.Name)"
          AlgorithmSpecification = {
            TrainingImage     = "763104351884.dkr.ecr.${local.region}.amazonaws.com/xgboost:1.7-1"
            TrainingInputMode = "File"
          }
          RoleArn = aws_iam_role.sagemaker_execution.arn
          InputDataConfig = [
            {
              ChannelName = "training"
              DataSource = {
                S3DataSource = {
                  S3DataType             = "S3Prefix"
                  S3Uri                  = "s3://${aws_s3_bucket.refined.bucket}/training/"
                  S3DataDistributionType = "FullyReplicated"
                }
              }
            }
          ]
          OutputDataConfig = {
            S3OutputPath = "s3://${aws_s3_bucket.models.bucket}/xpts/"
          }
          ResourceConfig = {
            InstanceCount  = 1
            InstanceType   = var.sagemaker_instance_type
            VolumeSizeInGB = 30
          }
          StoppingCondition = {
            MaxRuntimeInSeconds = 3600
          }
          HyperParameters = {
            objective         = "reg:squarederror"
            num_round         = "200"
            max_depth         = "6"
            eta               = "0.1"
            subsample         = "0.8"
            colsample_bytree  = "0.8"
          }
        }
        ResultPath = "$.training_result"
        Next       = "NotifySuccess"
        Catch = [
          {
            ErrorEquals = ["States.ALL"]
            Next        = "NotifyFailure"
          }
        ]
      }
      NotifySuccess = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message = {
            "status"  = "SUCCESS"
            "message" = "FPL Training Pipeline completed successfully"
          }
          Subject = "FPL Optimizer - Training Pipeline Success"
        }
        End = true
      }
      NotifyFailure = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn = aws_sns_topic.alerts.arn
          Message = {
            "status"  = "FAILED"
            "message" = "FPL Training Pipeline failed"
          }
          Subject = "FPL Optimizer - Training Pipeline FAILED"
        }
        End = true
      }
    }
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.step_functions.arn}:*"
    include_execution_data = true
    level                  = "ERROR"
  }
}

