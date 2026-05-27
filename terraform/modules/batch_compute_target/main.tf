locals {
  image_type = var.accelerator == "nvidia" ? "ECS_AL2023_NVIDIA" : "ECS_AL2023"
}

resource "aws_batch_compute_environment" "this" {
  name         = var.name
  type         = "MANAGED"
  state        = "ENABLED"
  service_role = var.batch_service_role_arn

  compute_resources {
    type                = var.use_spot ? "SPOT" : "EC2"
    min_vcpus           = var.min_vcpus
    max_vcpus           = var.max_vcpus
    instance_type       = [var.instance_type]
    subnets             = var.subnet_ids
    security_group_ids  = var.security_group_ids
    instance_role       = var.ecs_instance_profile_arn
    allocation_strategy = var.use_spot ? "SPOT_PRICE_CAPACITY_OPTIMIZED" : "BEST_FIT_PROGRESSIVE"
    spot_iam_fleet_role = var.use_spot ? var.spot_fleet_role_arn : null

    ec2_configuration {
      image_type = local.image_type
    }
  }

  tags = var.tags

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_batch_job_queue" "this" {
  name     = "${var.name}-queue"
  state    = "ENABLED"
  priority = 1

  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.this.arn
  }

  tags = var.tags
}
