locals {
  name_prefix   = "${var.project_name}-${var.environment}"
  ecr_repo_name = "${local.name_prefix}-benchmark"

  common_tags = merge(var.default_tags, {
    Environment = var.environment
  })

  results_bucket_name = substr(
    lower(replace("${local.name_prefix}-${data.aws_caller_identity.current.account_id}-${var.aws_region}-artifacts", ".", "-")),
    0,
    63,
  )

  spot_enabled = anytrue([
    for _, target in var.benchmark_targets : try(target.use_spot, false)
  ])
}
