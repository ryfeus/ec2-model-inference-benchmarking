#!/usr/bin/env bash

set -euo pipefail

if [[ -z "${ECR_REPOSITORY_URL:-}" ]]; then
  echo "ECR_REPOSITORY_URL must be set" >&2
  exit 1
fi

registry_host="${ECR_REPOSITORY_URL%%/*}"
region="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}"

if [[ -z "${region}" ]]; then
  echo "AWS_REGION or AWS_DEFAULT_REGION must be set, or aws configure must return a region" >&2
  exit 1
fi

aws ecr get-login-password --region "${region}" | docker login --username AWS --password-stdin "${registry_host}"
