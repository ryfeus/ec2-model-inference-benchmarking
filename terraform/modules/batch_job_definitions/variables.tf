variable "name_prefix" {
  type = string
}

variable "cpu_x86_image_uri" {
  type = string
}

variable "cpu_arm64_image_uri" {
  type = string
}

variable "gpu_cuda_image_uri" {
  type = string
}

variable "gliner2_cpu_x86_image_uri" {
  type = string
}

variable "gliner2_cpu_arm64_image_uri" {
  type = string
}

variable "gliner2_gpu_cuda_image_uri" {
  type = string
}

variable "job_role_arn" {
  type = string
}

variable "execution_role_arn" {
  type = string
}

variable "log_group_name" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "tags" {
  type = map(string)
}
