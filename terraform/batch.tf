resource "aws_cloudwatch_log_group" "batch" {
  name              = "/aws/batch/${local.name_prefix}"
  retention_in_days = var.batch_log_retention_days
  tags              = local.common_tags
}

module "batch_targets" {
  source = "./modules/batch_compute_target"

  for_each = var.benchmark_targets

  name                     = "${local.name_prefix}-${replace(each.value.instance_type, ".", "-")}"
  instance_type            = each.value.instance_type
  accelerator              = each.value.accelerator
  arch                     = each.value.arch
  use_spot                 = try(each.value.use_spot, false)
  min_vcpus                = try(each.value.min_vcpus, 0)
  max_vcpus                = each.value.max_vcpus
  subnet_ids               = aws_subnet.public[*].id
  security_group_ids       = [aws_security_group.batch.id]
  batch_service_role_arn   = aws_iam_role.batch_service.arn
  ecs_instance_profile_arn = aws_iam_instance_profile.batch_ecs_instance.arn
  spot_fleet_role_arn      = local.spot_enabled ? aws_iam_role.spot_fleet[0].arn : null
  tags = merge(local.common_tags, {
    InstanceType = each.value.instance_type
    Accelerator  = each.value.accelerator
    Arch         = each.value.arch
  })
}

module "job_definitions" {
  source = "./modules/batch_job_definitions"

  name_prefix         = local.name_prefix
  cpu_x86_image_uri   = "${aws_ecr_repository.benchmark.repository_url}:${var.cpu_x86_image_tag}"
  cpu_arm64_image_uri = "${aws_ecr_repository.benchmark.repository_url}:${var.cpu_arm64_image_tag}"
  gpu_cuda_image_uri  = "${aws_ecr_repository.benchmark.repository_url}:${var.gpu_cuda_image_tag}"
  gliner2_cpu_x86_image_uri   = "${aws_ecr_repository.benchmark.repository_url}:${var.gliner2_cpu_x86_image_tag}"
  gliner2_cpu_arm64_image_uri = "${aws_ecr_repository.benchmark.repository_url}:${var.gliner2_cpu_arm64_image_tag}"
  gliner2_gpu_cuda_image_uri  = "${aws_ecr_repository.benchmark.repository_url}:${var.gliner2_gpu_cuda_image_tag}"
  job_role_arn        = aws_iam_role.batch_job.arn
  execution_role_arn  = aws_iam_role.ecs_task_execution.arn
  log_group_name      = aws_cloudwatch_log_group.batch.name
  aws_region          = var.aws_region
  tags                = local.common_tags
}
