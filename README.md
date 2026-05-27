# ec2-inference-benchmarking

This project provisions an AWS Batch and Step Functions workflow for benchmarking ONNX inference across exact EC2 instance types. It builds benchmark matrices locally, submits jobs through Step Functions, runs them on EC2-backed Batch compute environments, and writes result JSON files to S3 for aggregation.

## Overview

The repository includes:

- Terraform for VPC, S3, ECR, AWS Batch, Step Functions, and CodeBuild resources
- Benchmark workers for plain ONNX Runtime and experimental `gliner2-onnx` workloads
- Config-driven model and instance matrices
- Local scripts for staging model/input assets, generating execution payloads, and aggregating results
- Docker build flows for local image builds and remote CodeBuild-based image builds

## Architecture

```text
local CLI/scripts
  -> Step Functions benchmark state machine
  -> Map state over benchmark matrix
  -> AWS Batch job queue per exact EC2 instance type
  -> EC2-backed Batch worker container
  -> S3 models / inputs / results
```

## Prerequisites

- AWS CLI
- Terraform
- Docker Buildx
- Python 3.11+

## AWS Auth

```bash
export AWS_PROFILE=default
export AWS_SDK_LOAD_CONFIG=1
eval "$(aws configure export-credentials --profile default --format env)"
```

## Deploy Infrastructure

```bash
cd terraform
terraform init
terraform apply
terraform output -json > ../terraform-output.json
```

## Build Images

Local image builds:

```bash
export ECR_REPOSITORY_URL=$(jq -r .ecr_repository_url.value terraform-output.json)
./scripts/ecr_login.sh
make docker-build-cpu
make docker-build-gpu
```

The CPU path uses explicit arch tags and the GPU path uses a shared CUDA tag:

```bash
docker buildx build \
  --platform linux/amd64 \
  -f docker/Dockerfile.cpu \
  -t "$ECR_REPOSITORY_URL:cpu-x86" \
  --push .

docker buildx build \
  --platform linux/arm64 \
  -f docker/Dockerfile.cpu \
  -t "$ECR_REPOSITORY_URL:cpu-arm64" \
  --push .

docker buildx build \
  --platform linux/amd64 \
  -f docker/Dockerfile.gpu-cuda \
  -t "$ECR_REPOSITORY_URL:gpu-cuda" \
  --push .
```

Remote CodeBuild image build is also available when the local machine should not build or push large images:

```bash
export ECR_REPOSITORY_URL=$(jq -r .ecr_repository_url.value terraform-output.json)
export CODEBUILD_PROJECT=$(jq -r .codebuild_project_name.value terraform-output.json)
export SOURCE_BUCKET=$(jq -r .codebuild_source_bucket_name.value terraform-output.json)
export SOURCE_PREFIX=$(jq -r .codebuild_source_prefix.value terraform-output.json)

CODEBUILD_PROJECT="$CODEBUILD_PROJECT" \
SOURCE_BUCKET="$SOURCE_BUCKET" \
SOURCE_PREFIX="$SOURCE_PREFIX" \
IMAGE_REPO_NAME="${ECR_REPOSITORY_URL#*/}" \
BASE_IMAGE="$ECR_REPOSITORY_URL:gpu-cuda" \
make remote-build-gliner2-gpu
```

## Upload Sample Assets

```bash
export BUCKET=$(jq -r .results_bucket_name.value terraform-output.json)
aws s3 cp ./sample-models/identity.onnx "s3://$BUCKET/models/identity.onnx"
aws s3 cp ./sample-inputs/identity/ "s3://$BUCKET/inputs/identity/" --recursive
```

The checked-in sample model at `sample-models/identity.onnx` is pinned to ONNX `IR 11` and opset `13` so it works with both the CPU image and the current GPU image (`onnxruntime-gpu 1.23.2`). If your bucket already contains an older copy, rerun the upload command above to refresh `models/identity.onnx`.

## Generate Execution Input

Single-model execution input:

```bash
python3 scripts/build_execution_input.py \
  --terraform-output terraform-output.json \
  --model-s3-uri "s3://$BUCKET/models/identity.onnx" \
  --inputs-s3-uri "s3://$BUCKET/inputs/identity/" \
  --results-prefix-s3-uri "s3://$BUCKET/results/run-001/" \
  --targets c8i_xlarge,c8g_xlarge,g6_xlarge \
  --batch-sizes 1,4,8 \
  --concurrency-values 1,2,4 \
  --warmup-iterations 20 \
  --benchmark-iterations 200 \
  --output execution-input.json
```

Config-driven matrix flow:

```bash
export BUCKET=$(jq -r .results_bucket_name.value terraform-output.json)

python3 scripts/stage_matrix_assets.py \
  --config-dir configs \
  --matrix-id p1a_smoke \
  --bucket-name "$BUCKET" \
  --prefix phase1a \
  --output-manifest .build/p1a-smoke-assets.json

python3 scripts/build_execution_input.py \
  --terraform-output terraform-output.json \
  --config-dir configs \
  --matrix-id p1a_smoke \
  --assets-manifest .build/p1a-smoke-assets.json \
  --results-prefix-s3-uri "s3://$BUCKET/results/p1a-smoke/" \
  --output execution-input-p1a-smoke.json
```

## Start a Benchmark Run

```bash
export STATE_MACHINE_ARN=$(jq -r .state_machine_arn.value terraform-output.json)

aws stepfunctions start-execution \
  --state-machine-arn "$STATE_MACHINE_ARN" \
  --input file://execution-input-p1a-smoke.json
```

Check execution state:

```bash
aws stepfunctions describe-execution --execution-arn <execution-arn>
```

## Aggregate Results

```bash
python3 scripts/aggregate_results.py \
  --results-prefix-s3-uri "s3://$BUCKET/results/run-001/" \
  --output results.csv
```

## Implementation Notes

- CPU Batch compute environments use `ECS_AL2023`
- GPU Batch compute environments use `ECS_AL2023_NVIDIA`
- The Step Functions role includes `batch:TagResource`
- The benchmark runner scratch directory bug is fixed in `benchmark/s3_io.py`
- Plain ONNX Runtime workloads use staged model assets and generated `.npy` input bundles
- GLiNER2 support uses an experimental `gliner2-onnx` runtime path
- The remote CodeBuild flow uploads a filtered source zip to S3, starts a dedicated CodeBuild project, and streams CloudWatch logs locally
- GPU CodeBuild builds should use the private ECR `gpu-cuda` image as `BASE_IMAGE`; direct CodeBuild pulls from `docker.io/nvidia/cuda` hit Docker Hub rate limits

## Useful Commands

```bash
make terraform-init
make terraform-plan
make terraform-apply
make terraform-output
make test
```
