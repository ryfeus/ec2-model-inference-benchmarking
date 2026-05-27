variable "aws_region" {
  type        = string
  description = "AWS region to deploy into."
  default     = "us-west-2"
}

variable "project_name" {
  type        = string
  description = "Project name prefix."
  default     = "onnx-ec2-benchmark"
}

variable "environment" {
  type        = string
  description = "Environment name."
  default     = "dev"
}

variable "default_tags" {
  type        = map(string)
  description = "Default tags."
  default = {
    Project   = "onnx-ec2-benchmark"
    ManagedBy = "terraform"
  }
}

variable "benchmark_targets" {
  description = "Map of benchmark compute targets. One item creates one Batch compute environment and one Batch queue."
  type = map(object({
    instance_type = string
    arch          = string
    accelerator   = string
    use_spot      = optional(bool, false)
    min_vcpus     = optional(number, 0)
    max_vcpus     = number
    job_vcpus     = number
    job_memory    = number
    job_gpus      = optional(number, 0)
  }))

  default = {
    c8a_xlarge = {
      instance_type = "c8a.xlarge"
      arch          = "x86_64"
      accelerator   = "cpu"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 7000
      job_gpus      = 0
    }
    c8i_xlarge = {
      instance_type = "c8i.xlarge"
      arch          = "x86_64"
      accelerator   = "cpu"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 7000
      job_gpus      = 0
    }
    c8g_xlarge = {
      instance_type = "c8g.xlarge"
      arch          = "arm64"
      accelerator   = "cpu"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 7000
      job_gpus      = 0
    }
    g4dn_xlarge = {
      instance_type = "g4dn.xlarge"
      arch          = "x86_64"
      accelerator   = "nvidia"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 14000
      job_gpus      = 1
    }
    g5_xlarge = {
      instance_type = "g5.xlarge"
      arch          = "x86_64"
      accelerator   = "nvidia"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 14000
      job_gpus      = 1
    }
    g6_xlarge = {
      instance_type = "g6.xlarge"
      arch          = "x86_64"
      accelerator   = "nvidia"
      max_vcpus     = 16
      job_vcpus     = 4
      job_memory    = 14000
      job_gpus      = 1
    }
  }
}

variable "max_map_concurrency" {
  type        = number
  description = "Max parallel benchmark jobs in Step Functions Map state."
  default     = 3
}

variable "cpu_x86_image_tag" {
  type        = string
  description = "CPU x86 benchmark image tag."
  default     = "cpu-x86"
}

variable "cpu_arm64_image_tag" {
  type        = string
  description = "CPU arm64 benchmark image tag."
  default     = "cpu-arm64"
}

variable "gpu_cuda_image_tag" {
  type        = string
  description = "GPU CUDA benchmark image tag."
  default     = "gpu-cuda"
}

variable "gliner2_cpu_x86_image_tag" {
  type        = string
  description = "GLiNER2 ONNX CPU x86 benchmark image tag."
  default     = "gliner2-onnx-cpu-x86"
}

variable "gliner2_cpu_arm64_image_tag" {
  type        = string
  description = "GLiNER2 ONNX CPU arm64 benchmark image tag."
  default     = "gliner2-onnx-cpu-arm64"
}

variable "gliner2_gpu_cuda_image_tag" {
  type        = string
  description = "GLiNER2 ONNX GPU CUDA benchmark image tag."
  default     = "gliner2-onnx-gpu-cuda"
}

variable "batch_log_retention_days" {
  type        = number
  description = "Retention period for Batch job logs."
  default     = 30
}

variable "codebuild_compute_type" {
  type        = string
  description = "CodeBuild compute type."
  default     = "BUILD_GENERAL1_MEDIUM"
}

variable "codebuild_image" {
  type        = string
  description = "CodeBuild managed image."
  default     = "aws/codebuild/amazonlinux-x86_64-standard:5.0"
}

variable "codebuild_source_prefix" {
  type        = string
  description = "S3 prefix for uploaded CodeBuild source zips."
  default     = "codebuild-source"
}

variable "codebuild_force_destroy_source_bucket" {
  type        = bool
  description = "Whether to force destroy the CodeBuild source bucket."
  default     = false
}

variable "codebuild_log_retention_days" {
  type        = number
  description = "Retention period for CodeBuild logs."
  default     = 30
}
