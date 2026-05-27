resource "aws_batch_job_definition" "onnx_cpu_x86" {
  name                  = "${var.name_prefix}-onnx-cpu-x86"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.cpu_x86_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "2048" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cpu" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "onnx-cpu"
      }
    }
  })

  tags = var.tags
}

resource "aws_batch_job_definition" "onnx_cpu_arm64" {
  name                  = "${var.name_prefix}-onnx-cpu-arm64"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.cpu_arm64_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "2048" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cpu" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "onnx-cpu-arm64"
      }
    }
  })

  tags = var.tags
}

resource "aws_batch_job_definition" "onnx_gpu_cuda" {
  name                  = "${var.name_prefix}-onnx-gpu-cuda"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.gpu_cuda_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "4096" },
      { type = "GPU", value = "1" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cuda" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "onnx-gpu-cuda"
      }
    }
  })

  tags = var.tags
}

resource "aws_batch_job_definition" "gliner2_cpu_x86" {
  name                  = "${var.name_prefix}-gliner2-cpu-x86"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.gliner2_cpu_x86_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "2048" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cpu" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "gliner2-cpu"
      }
    }
  })

  tags = var.tags
}

resource "aws_batch_job_definition" "gliner2_cpu_arm64" {
  name                  = "${var.name_prefix}-gliner2-cpu-arm64"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.gliner2_cpu_arm64_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "2048" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cpu" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "gliner2-cpu-arm64"
      }
    }
  })

  tags = var.tags
}

resource "aws_batch_job_definition" "gliner2_gpu_cuda" {
  name                  = "${var.name_prefix}-gliner2-gpu-cuda"
  type                  = "container"
  platform_capabilities = ["EC2"]

  container_properties = jsonencode({
    image            = var.gliner2_gpu_cuda_image_uri
    jobRoleArn       = var.job_role_arn
    executionRoleArn = var.execution_role_arn
    command          = ["python", "-m", "benchmark.run"]
    resourceRequirements = [
      { type = "VCPU", value = "1" },
      { type = "MEMORY", value = "4096" },
      { type = "GPU", value = "1" }
    ]
    environment = [
      { name = "DEFAULT_EXECUTION_PROVIDER", value = "cuda" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "gliner2-gpu-cuda"
      }
    }
  })

  tags = var.tags
}
