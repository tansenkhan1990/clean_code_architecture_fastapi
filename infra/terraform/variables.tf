variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "eu-west-1"
}

variable "project" {
  description = "Short project name used in resource names"
  type        = string
  default     = "ecommerce"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "production"

  validation {
    condition     = contains(["development", "staging", "production"], var.environment)
    error_message = "environment must be development, staging or production"
  }
}

variable "vpc_cidr" {
  description = "VPC CIDR block"
  type        = string
  default     = "10.42.0.0/16"
}

variable "app_image" {
  description = "Fully qualified image URI (ECR repository:tag) to deploy"
  type        = string
}

variable "desired_count" {
  description = "Number of API tasks"
  type        = number
  default     = 2
}

variable "task_cpu" {
  description = "Fargate CPU units"
  type        = number
  default     = 512
}

variable "task_memory" {
  description = "Fargate memory (MiB)"
  type        = number
  default     = 1024
}

variable "db_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t4g.micro"
}

variable "db_name" {
  description = "Initial database name"
  type        = string
  default     = "ecommerce"
}

variable "db_username" {
  description = "Database master username"
  type        = string
  default     = "app"
}

variable "redis_node_type" {
  description = "ElastiCache node type"
  type        = string
  default     = "cache.t4g.micro"
}

variable "enable_msk" {
  description = "Provision MSK for Kafka integration events"
  type        = bool
  default     = false
}

variable "jwt_issuer" {
  description = "JWT issuer"
  type        = string
  default     = "ecommerce-backend"
}

variable "jwt_audience" {
  description = "JWT audience"
  type        = string
  default     = "ecommerce-api"
}

variable "bootstrap_admin_emails" {
  description = "Comma-separated emails granted admin at registration"
  type        = string
  default     = ""
}

variable "cors_origins" {
  description = "Comma-separated browser origins; empty disables CORS"
  type        = string
  default     = ""
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention"
  type        = number
  default     = 30
}
