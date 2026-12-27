# One alert channel for the whole pipeline: an SNS topic that emails me.
# - CloudWatch alarm on imdp-convert errors (a raw month wasn't converted)
# - The ingest workflow publishes here when it fails (see .github/workflows/ingest.yml)

variable "alert_email" {
  description = "Where alerts are emailed. Set in infra/terraform.tfvars (gitignored), never in code."
  type        = string
  sensitive   = true
}

resource "aws_sns_topic" "alerts" {
  name = "imdp-alerts"
}

# AWS emails a confirmation link first; alerts only arrive after you click it
resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_metric_alarm" "convert_errors" {
  alarm_name        = "imdp-convert-errors"
  alarm_description = "imdp-convert failed: a raw transport month was not converted to Parquet. Logs: /aws/lambda/imdp-convert"

  namespace   = "AWS/Lambda"
  metric_name = "Errors"
  dimensions = {
    FunctionName = aws_lambda_function.convert.function_name
  }

  statistic           = "Sum"
  period              = 300 # 5 minutes
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching" # no invocations = nothing wrong

  alarm_actions = [aws_sns_topic.alerts.arn] # email when it goes into ALARM
  ok_actions    = [aws_sns_topic.alerts.arn] # and when it recovers
}

output "alerts_topic_arn" {
  value = aws_sns_topic.alerts.arn
}
