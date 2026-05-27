#!/usr/bin/env bash
set -euo pipefail

require_env() {
  local name="$1"
  if [[ -z "${!name:-}" ]]; then
    echo "Missing required environment variable: $name" >&2
    exit 1
  fi
}

require_env CODEBUILD_PROJECT
require_env SOURCE_BUCKET

AWS_REGION="${AWS_REGION:-us-west-2}"
SOURCE_PREFIX="${SOURCE_PREFIX:-codebuild-source}"
IMAGE_TAG="${IMAGE_TAG:-dev}"
DOCKERFILE="${DOCKERFILE:-docker/Dockerfile.cpu}"
IMAGE_REPO_NAME="${IMAGE_REPO_NAME:-$(jq -r '.ecr_repository_url.value' terraform-output.json | awk -F/ '{print $2}')}"
BUILD_CONTEXT="${BUILD_CONTEXT:-.}"
BASE_IMAGE="${BASE_IMAGE:-}"
ZIP_NAME="${ZIP_NAME:-source-$(date -u +%Y%m%dT%H%M%SZ).zip}"
LOG_POLL_SECONDS="${LOG_POLL_SECONDS:-10}"

tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

zip_path="$tmp_dir/$ZIP_NAME"
s3_key="$SOURCE_PREFIX/$ZIP_NAME"
s3_uri="s3://$SOURCE_BUCKET/$s3_key"

zip_excludes=(
  ".git/*"
  ".terraform/*"
  "terraform/.terraform/*"
  ".venv/*"
  "venv/*"
  ".build/*"
  "__pycache__/*"
  ".pytest_cache/*"
  ".mypy_cache/*"
  ".ruff_cache/*"
  "node_modules/*"
  "dist/*"
  "build/*"
  "*.tfstate"
  "*.tfstate.backup"
  "*.tfplan"
  "*.zip"
  ".DS_Store"
  "terraform-output.json"
  "execution-input-*.json"
  "data/*"
  "models/*"
  "results/*"
)

if [[ -n "${EXTRA_EXCLUDES:-}" ]]; then
  while IFS= read -r pattern; do
    [[ -n "$pattern" ]] && zip_excludes+=("$pattern")
  done < <(printf '%s\n' "$EXTRA_EXCLUDES")
fi

echo "Creating source archive: $zip_path"
zip -q -r "$zip_path" . -x "${zip_excludes[@]}"

echo "Uploading source archive to $s3_uri"
aws s3 cp "$zip_path" "$s3_uri" --region "$AWS_REGION" >/dev/null

version_id="$(aws s3api head-object \
  --bucket "$SOURCE_BUCKET" \
  --key "$s3_key" \
  --region "$AWS_REGION" \
  --query 'VersionId' \
  --output text 2>/dev/null || true)"

start_args=(
  --project-name "$CODEBUILD_PROJECT"
  --region "$AWS_REGION"
  --source-type-override S3
  --source-location-override "$SOURCE_BUCKET/$s3_key"
  --environment-variables-override
  "name=IMAGE_REPO_NAME,value=$IMAGE_REPO_NAME,type=PLAINTEXT"
  "name=IMAGE_TAG,value=$IMAGE_TAG,type=PLAINTEXT"
  "name=DOCKERFILE,value=$DOCKERFILE,type=PLAINTEXT"
  "name=BUILD_CONTEXT,value=$BUILD_CONTEXT,type=PLAINTEXT"
  "name=BASE_IMAGE,value=$BASE_IMAGE,type=PLAINTEXT"
)

if [[ -n "$version_id" && "$version_id" != "None" ]]; then
  start_args+=(--source-version "$version_id")
fi

echo "Starting CodeBuild project $CODEBUILD_PROJECT"
build_json="$(aws codebuild start-build "${start_args[@]}")"
build_id="$(jq -r '.build.id' <<<"$build_json")"

if [[ -z "$build_id" || "$build_id" == "null" ]]; then
  echo "Failed to start CodeBuild build" >&2
  exit 1
fi

echo "Build ID: $build_id"

log_group=""
log_stream=""
while [[ -z "$log_group" || "$log_group" == "null" || -z "$log_stream" || "$log_stream" == "null" ]]; do
  sleep "$LOG_POLL_SECONDS"
  build_state="$(aws codebuild batch-get-builds --ids "$build_id" --region "$AWS_REGION")"
  log_group="$(jq -r '.builds[0].logs.groupName' <<<"$build_state")"
  log_stream="$(jq -r '.builds[0].logs.streamName' <<<"$build_state")"
  build_status="$(jq -r '.builds[0].buildStatus' <<<"$build_state")"
  if [[ "$build_status" == "FAILED" || "$build_status" == "FAULT" || "$build_status" == "STOPPED" || "$build_status" == "TIMED_OUT" ]]; then
    break
  fi
done

tail_pid=""
if [[ -n "$log_group" && "$log_group" != "null" && -n "$log_stream" && "$log_stream" != "null" ]]; then
  echo "Streaming logs from $log_group / $log_stream"
  aws logs tail "$log_group" --log-stream-names "$log_stream" --follow --region "$AWS_REGION" &
  tail_pid="$!"
fi

final_status=""
while :; do
  sleep "$LOG_POLL_SECONDS"
  build_state="$(aws codebuild batch-get-builds --ids "$build_id" --region "$AWS_REGION")"
  final_status="$(jq -r '.builds[0].buildStatus' <<<"$build_state")"
  case "$final_status" in
    SUCCEEDED|FAILED|FAULT|STOPPED|TIMED_OUT)
      break
      ;;
  esac
done

if [[ -n "$tail_pid" ]]; then
  kill "$tail_pid" >/dev/null 2>&1 || true
fi

echo "CodeBuild completed with status: $final_status"
if [[ "$final_status" != "SUCCEEDED" ]]; then
  exit 1
fi
