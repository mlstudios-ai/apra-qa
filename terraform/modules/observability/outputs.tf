output "sns_topic_arn" {
  description = "SNS topic ARN alarms publish to (email-subscribed)."
  value       = aws_sns_topic.alarms.arn
}
