output "compute_environment_arn" {
  value = aws_batch_compute_environment.this.arn
}

output "job_queue_arn" {
  value = aws_batch_job_queue.this.arn
}

output "job_queue_name" {
  value = aws_batch_job_queue.this.name
}
