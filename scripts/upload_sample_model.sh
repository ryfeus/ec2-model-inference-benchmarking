#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 3 ]]; then
  echo "usage: $0 <bucket> <model.onnx> <inputs-dir>" >&2
  exit 1
fi

bucket="$1"
model_path="$2"
inputs_dir="$3"

aws s3 cp "${model_path}" "s3://${bucket}/models/$(basename "${model_path}")"
aws s3 cp "${inputs_dir}" "s3://${bucket}/inputs/$(basename "${inputs_dir}")/" --recursive
