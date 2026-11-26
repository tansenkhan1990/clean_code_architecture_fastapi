output "alb_dns_name" {
  description = "Public DNS name for the API"
  value       = aws_lb.main.dns_name
}

output "ecr_repository_url" {
  description = "Push the application image here"
  value       = aws_ecr_repository.app.repository_url
}

output "rds_endpoint" {
  description = "RDS endpoint (private)"
  value       = aws_db_instance.main.endpoint
  sensitive   = true
}

output "redis_endpoint" {
  description = "ElastiCache endpoint (private)"
  value       = aws_elasticache_cluster.redis.cache_nodes[0].address
}

output "app_secret_arn" {
  description = "Secrets Manager secret holding DATABASE_URL and JWT_SECRET"
  value       = aws_secretsmanager_secret.app.arn
}

output "msk_bootstrap_brokers" {
  description = "MSK bootstrap brokers when enabled"
  value       = var.enable_msk ? aws_msk_cluster.events[0].bootstrap_brokers : null
}
