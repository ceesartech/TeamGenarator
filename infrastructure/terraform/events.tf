# EventBridge Rules for Scheduled Pipelines

# Scoring Pipeline Schedule
resource "aws_cloudwatch_event_rule" "scoring_schedule" {
  name                = "${local.full_prefix}-scoring-schedule"
  description         = "Trigger scoring pipeline daily"
  schedule_expression = var.scoring_schedule
  state               = "ENABLED"
}

resource "aws_cloudwatch_event_target" "scoring_pipeline" {
  rule     = aws_cloudwatch_event_rule.scoring_schedule.name
  arn      = aws_sfn_state_machine.scoring_pipeline.arn
  role_arn = aws_iam_role.eventbridge_sfn.arn

  input = jsonencode({
    source = "scheduled"
  })
}

# Training Pipeline Schedule
resource "aws_cloudwatch_event_rule" "training_schedule" {
  name                = "${local.full_prefix}-training-schedule"
  description         = "Trigger training pipeline weekly"
  schedule_expression = var.training_schedule
  state               = "ENABLED"
}

resource "aws_cloudwatch_event_target" "training_pipeline" {
  rule     = aws_cloudwatch_event_rule.training_schedule.name
  arn      = aws_sfn_state_machine.training_pipeline.arn
  role_arn = aws_iam_role.eventbridge_sfn.arn

  input = jsonencode({
    source = "scheduled"
  })
}

# EventBridge IAM Role
resource "aws_iam_role" "eventbridge_sfn" {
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

resource "aws_iam_role_policy" "eventbridge_sfn" {
  name = "${local.full_prefix}-eventbridge-sfn"
  role = aws_iam_role.eventbridge_sfn.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = "states:StartExecution"
        Resource = [
          aws_sfn_state_machine.scoring_pipeline.arn,
          aws_sfn_state_machine.training_pipeline.arn
        ]
      }
    ]
  })
}

