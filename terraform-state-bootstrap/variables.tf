variable "aws_region" {
  description = "AWS region for the Terraform state bucket."
  type        = string
  default     = "us-west-2"
}

variable "state_bucket_name" {
  description = "Globally unique S3 bucket name for Terraform state."
  type        = string
}

variable "enable_lifecycle_policy" {
  description = "Whether to expire old noncurrent state object versions."
  type        = bool
  default     = true
}

variable "noncurrent_version_expiration_days" {
  description = "Days before old noncurrent object versions are expired."
  type        = number
  default     = 365
}
