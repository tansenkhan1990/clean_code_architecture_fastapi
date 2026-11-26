# AWS baseline (Terraform)

This directory is a reviewed starting point, **not an applied deployment**. It
was written without a Terraform binary available in the development
environment, so run `terraform fmt`, `terraform validate` and `terraform plan`
before trusting it.

## What it creates

- VPC, two public subnets, two private subnets, single NAT gateway, routing
- Application Load Balancer with `/health` target-group checks
- ECS/Fargate service (2 tasks by default) with autoscaling on CPU
- RDS PostgreSQL 16 in private subnets, encrypted, Multi-AZ in production
- ElastiCache Redis 7 in private subnets
- ECR repository with image scanning and immutable tags
- Secrets Manager secret containing `DATABASE_URL` and `JWT_SECRET`
- CloudWatch log group, ECS execution role limited to the app secret
- Optional MSK cluster (`enable_msk = true`)

Kafka stays optional because MSK is the most expensive dependency and the local
Compose stack is the Kafka reference. With `enable_msk = false`, the application
uses its log publisher; the outbox still provides at-least-once delivery to
whatever publisher is configured.

## Usage

```bash
cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # edit app_image
export AWS_PROFILE=your-profile
terraform init
terraform fmt -check
terraform validate
terraform plan -out tfplan
terraform apply tfplan
```

Then configure your deploy pipeline to:

1. Build and push the image to the ECR repository.
2. Run `alembic upgrade head` as a one-off ECS task (same image, private subnets).
3. Update the ECS service with the new task definition.

Do not run migrations in the container start command in production: rolling
deployments would race.

## Before production

- Add ACM + HTTPS listener and redirect HTTP.
- Move to remote state (S3 + DynamoDB locking) and enable state encryption.
- Add WAF, VPC flow logs and ALB access logs.
- Choose Multi-AZ RDS, backup retention, deletion protection and a final snapshot.
- Add a task role only for the AWS APIs the application actually calls.
- Decide whether MSK is worth its cost versus an external event bus.
- Restrict egress from the service security group.
- Add CloudWatch alarms for ALB 5xx, p99 latency, RDS connections, outbox depth
  (scrape `/metrics` with AMP or Prometheus) and consumer lag.

## Cost warning

NAT gateway, ALB, RDS and MSK all bill hourly. Tear the stack down after the
exercise if it is not needed.
