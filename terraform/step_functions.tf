resource "aws_sfn_state_machine" "benchmark" {
  name     = "${local.name_prefix}-benchmark"
  role_arn = aws_iam_role.step_functions.arn

  definition = templatefile("${path.module}/templates/benchmark_state_machine.asl.json", {
    max_map_concurrency = var.max_map_concurrency
  })

  tags = local.common_tags
}
