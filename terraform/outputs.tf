output "results_bucket_name" {
  value = aws_s3_bucket.benchmark.bucket
}

output "results_bucket_arn" {
  value = aws_s3_bucket.benchmark.arn
}

output "ecr_repository_url" {
  value = aws_ecr_repository.benchmark.repository_url
}

output "codebuild_source_bucket_name" {
  value = aws_s3_bucket.codebuild_source.bucket
}

output "codebuild_source_prefix" {
  value = var.codebuild_source_prefix
}

output "codebuild_project_name" {
  value = aws_codebuild_project.image_build.name
}

output "codebuild_log_group_name" {
  value = aws_cloudwatch_log_group.codebuild.name
}

output "state_machine_arn" {
  value = aws_sfn_state_machine.benchmark.arn
}

output "cpu_job_definition_arn" {
  value = module.job_definitions.cpu_x86_job_definition_arn
}

output "cpu_x86_job_definition_arn" {
  value = module.job_definitions.cpu_x86_job_definition_arn
}

output "cpu_arm64_job_definition_arn" {
  value = module.job_definitions.cpu_arm64_job_definition_arn
}

output "gpu_cuda_job_definition_arn" {
  value = module.job_definitions.gpu_cuda_job_definition_arn
}

output "gliner2_cpu_x86_job_definition_arn" {
  value = module.job_definitions.gliner2_cpu_x86_job_definition_arn
}

output "gliner2_cpu_arm64_job_definition_arn" {
  value = module.job_definitions.gliner2_cpu_arm64_job_definition_arn
}

output "gliner2_gpu_cuda_job_definition_arn" {
  value = module.job_definitions.gliner2_gpu_cuda_job_definition_arn
}

output "benchmark_targets" {
  value = {
    for key, target in var.benchmark_targets : key => {
      instance_type = target.instance_type
      arch          = target.arch
      accelerator   = target.accelerator
      job_queue_arn = module.batch_targets[key].job_queue_arn
      job_vcpus     = target.job_vcpus
      job_memory    = target.job_memory
      job_gpus      = try(target.job_gpus, 0)
    }
  }
}
