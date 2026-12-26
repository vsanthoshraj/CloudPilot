output "eks_cluster_name" {
  description = "Amazon EKS cluster name."
  value       = aws_eks_cluster.main.name
}

output "ecr_repository_urls" {
  description = "Amazon ECR repository URLs."
  value       = { for k, v in aws_ecr_repository.repos : k => v.repository_url }
}

output "rds_endpoint" {
  description = "Private RDS PostgreSQL endpoint."
  value       = aws_db_instance.postgres.endpoint
}

output "redis_endpoint" {
  description = "Private ElastiCache Redis primary endpoint."
  value       = aws_elasticache_replication_group.redis.primary_endpoint_address
}

output "artifacts_bucket" {
  description = "Private S3 bucket for build archives and artifacts."
  value       = aws_s3_bucket.artifacts.bucket
}
