output "cpu_x86_job_definition_arn" {
  value = aws_batch_job_definition.onnx_cpu_x86.arn
}

output "cpu_arm64_job_definition_arn" {
  value = aws_batch_job_definition.onnx_cpu_arm64.arn
}

output "gpu_cuda_job_definition_arn" {
  value = aws_batch_job_definition.onnx_gpu_cuda.arn
}

output "gliner2_cpu_x86_job_definition_arn" {
  value = aws_batch_job_definition.gliner2_cpu_x86.arn
}

output "gliner2_cpu_arm64_job_definition_arn" {
  value = aws_batch_job_definition.gliner2_cpu_arm64.arn
}

output "gliner2_gpu_cuda_job_definition_arn" {
  value = aws_batch_job_definition.gliner2_gpu_cuda.arn
}
