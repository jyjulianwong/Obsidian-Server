# ---------------------------------------------------------------------------
# Monitoring — CloudWatch alarms -> SNS
#
# Signals worth waking up for on an auth service: the Lambda failing or being
# throttled, API Gateway returning 5xx, a spike in rejected requests (4xx,
# which includes 429s from the throttles in main.tf), and token requests from
# revoked/unknown devices (a leaked certificate being tried).
# ---------------------------------------------------------------------------

locals {
  apis = {
    auth = aws_apigatewayv2_api.auth.id
    jwks = aws_apigatewayv2_api.jwks.id
  }
}

resource "aws_sns_topic" "alerts" {
  name = "${local.scoped_prefix}-alerts"
}

resource "aws_sns_topic_subscription" "alerts_email" {
  count     = var.alarm_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

# --- Lambda ---------------------------------------------------------------

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "${local.scoped_prefix}-lambda-errors"
  alarm_description   = "Obsidian Lambda raised an unhandled error"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.auth.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "lambda_throttles" {
  alarm_name          = "${local.scoped_prefix}-lambda-throttles"
  alarm_description   = "Obsidian Lambda invocations were throttled"
  namespace           = "AWS/Lambda"
  metric_name         = "Throttles"
  dimensions          = { FunctionName = aws_lambda_function.auth.function_name }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# --- API Gateway (both the mTLS auth API and the public JWKS API) ----------

resource "aws_cloudwatch_metric_alarm" "api_5xx" {
  for_each = local.apis

  alarm_name          = "${local.scoped_prefix}-${each.key}-api-5xx"
  alarm_description   = "The ${each.key} API returned server errors"
  namespace           = "AWS/ApiGateway"
  metric_name         = "5xx"
  dimensions          = { ApiId = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "api_4xx" {
  for_each = local.apis

  alarm_name          = "${local.scoped_prefix}-${each.key}-api-4xx-spike"
  alarm_description   = "Spike of rejected (4xx, including throttled 429) requests on the ${each.key} API — probing or abuse"
  namespace           = "AWS/ApiGateway"
  metric_name         = "4xx"
  dimensions          = { ApiId = each.value }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = var.denied_request_alarm_threshold
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

# --- Application signal: revoked / unknown device asked for a token --------
# server/main.py logs "device_denied device_id=<id>" on every such attempt.

resource "aws_cloudwatch_log_metric_filter" "device_denied" {
  name           = "${local.scoped_prefix}-device-denied"
  log_group_name = aws_cloudwatch_log_group.auth.name
  pattern        = "\"device_denied\""

  metric_transformation {
    name          = "DeviceDenied"
    namespace     = "Obsidian"
    value         = "1"
    default_value = "0"
  }
}

resource "aws_cloudwatch_metric_alarm" "device_denied" {
  alarm_name          = "${local.scoped_prefix}-device-denied"
  alarm_description   = "Revoked or unknown devices are requesting tokens — a leaked or stale certificate may be in use"
  namespace           = "Obsidian"
  metric_name         = "DeviceDenied"
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = var.denied_request_alarm_threshold
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}
