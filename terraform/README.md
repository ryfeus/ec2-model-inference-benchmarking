# Terraform

This directory provisions the AWS infrastructure for EC2-backed ONNX benchmarking.

## Overview

The Terraform root manages:

- VPC and public subnets for AWS Batch worker instances
- S3 buckets for benchmark artifacts and results
- ECR repository for benchmark images
- AWS Batch compute environments and queues per instance type
- Batch job definitions for CPU, CUDA, and GLiNER2 workloads
- Step Functions state machine for matrix execution
- CodeBuild resources for remote Docker builds

## Prerequisites

- AWS CLI
- Terraform
- An authenticated AWS session with permission to create the required resources

## AWS Auth

```bash
export AWS_PROFILE=default
export AWS_SDK_LOAD_CONFIG=1
eval "$(aws configure export-credentials --profile default --format env)"
```

## Initialize And Apply

```bash
terraform init
terraform plan
terraform apply
terraform output -json > ../terraform-output.json
```

## Remote State

This root is configured for S3 remote state with native S3 lockfiles.

- Backend bucket: `REPLACE_WITH_TERRAFORM_STATE_BUCKET`
- Backend key: `ec2-inference-benchmarking/dev/terraform.tfstate`
- Locking: `use_lockfile = true`

If this directory already has local state, migrate it with:

```bash
mkdir -p ../.state-backups
cp terraform.tfstate ../.state-backups/terraform.tfstate.$(date +%Y%m%d-%H%M%S).backup
terraform init -migrate-state
terraform state list
terraform plan
```

## Outputs

```bash
terraform output -json > ../terraform-output.json
```

The generated `terraform-output.json` file is used by the local scripts for image builds, asset staging, execution payload generation, and benchmark launches.
