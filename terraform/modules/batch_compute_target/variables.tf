variable "name" {
  type = string
}

variable "instance_type" {
  type = string
}

variable "accelerator" {
  type = string
}

variable "arch" {
  type = string
}

variable "use_spot" {
  type = bool
}

variable "min_vcpus" {
  type = number
}

variable "max_vcpus" {
  type = number
}

variable "subnet_ids" {
  type = list(string)
}

variable "security_group_ids" {
  type = list(string)
}

variable "batch_service_role_arn" {
  type = string
}

variable "ecs_instance_profile_arn" {
  type = string
}

variable "spot_fleet_role_arn" {
  type    = string
  default = null
}

variable "tags" {
  type = map(string)
}
