from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

from benchmark.config import load_config_bundle
from benchmark.input_generation import generate_inputs_for_variant
from benchmark.model_audit import (
    docker_load_check,
    inspect_onnx_model,
    provider_load_check,
    resolve_model_artifact,
    write_audit_report,
)
from benchmark.phase1a import expand_input_variants
from benchmark.s3_io import upload_directory, upload_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stage Phase 1A benchmark model and input assets to S3.")
    parser.add_argument("--config-dir", default="configs")
    parser.add_argument("--matrix-id", required=True)
    parser.add_argument("--bucket-name", required=True)
    parser.add_argument("--prefix", default="phase1a")
    parser.add_argument("--output-manifest", required=True)
    parser.add_argument("--cpu-x86-image")
    parser.add_argument("--cpu-arm64-image")
    parser.add_argument("--gpu-image")
    return parser.parse_args()


def _s3_uri(bucket_name: str, key: str) -> str:
    return f"s3://{bucket_name}/{key}"


def _image_checks(model_path: Path, args: argparse.Namespace) -> dict[str, Any]:
    checks = {
        "host_cpu": provider_load_check(model_path, ["CPUExecutionProvider"]),
    }
    if args.cpu_x86_image:
        checks["cpu_x86_image"] = docker_load_check(
            model_path,
            args.cpu_x86_image,
            ["CPUExecutionProvider"],
            platform="linux/amd64",
        )
    if args.cpu_arm64_image:
        checks["cpu_arm64_image"] = docker_load_check(
            model_path,
            args.cpu_arm64_image,
            ["CPUExecutionProvider"],
            platform="linux/arm64",
        )
    if args.gpu_image:
        checks["gpu_image"] = docker_load_check(
            model_path,
            args.gpu_image,
            ["CPUExecutionProvider"],
            platform="linux/amd64",
            required_available_provider="CUDAExecutionProvider",
        )
    return checks


def _overall_status(inspection: Any, image_checks: dict[str, Any]) -> str:
    if inspection.uses_external_data:
        return "manual_review"
    if any(check.get("status") == "failed" for check in image_checks.values()):
        return "unsupported"
    if any(check.get("status") == "manual_review" for check in image_checks.values()):
        return "manual_review"
    return "supported"


def main() -> int:
    args = parse_args()
    targets, models, matrices = load_config_bundle(args.config_dir)
    matrix = matrices[args.matrix_id]
    selected_models = [models[model_id] for model_id in matrix.model_ids]

    manifest: dict[str, Any] = {
        "matrix_id": matrix.id,
        "description": matrix.description,
        "target_ids": matrix.ec2_target_ids,
        "models": {},
    }

    work_root = Path(".build") / "stage_matrix_assets" / args.matrix_id
    if work_root.exists():
        shutil.rmtree(work_root)
    temp_dir = work_root / "work"
    reports_dir = work_root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    for model in selected_models:
        resolved = resolve_model_artifact(model, temp_dir / "repos")
        model_path = Path(resolved.local_model_path)
        inspection = inspect_onnx_model(model_path)
        checks = _image_checks(model_path, args)
        status = _overall_status(inspection, checks)

        if model.runtime == "gliner2-onnx":
            model_key_prefix = f"{args.prefix}/models/{model.id}/"
            model_s3_uri = _s3_uri(args.bucket_name, model_key_prefix)
            upload_directory(resolved.local_repo_dir, model_s3_uri)
        else:
            model_key = f"{args.prefix}/models/{model.id}/{model_path.name}"
            model_s3_uri = _s3_uri(args.bucket_name, model_key)
            upload_file(model_path, model_s3_uri)

        input_variants: dict[str, Any] = {}
        if status == "supported":
            for variant in expand_input_variants(model):
                local_input_dir = temp_dir / "inputs" / model.id / variant.slug
                generate_inputs_for_variant(
                    model=model,
                    model_repo_dir=resolved.local_repo_dir,
                    model_path=resolved.local_model_path,
                    variant=variant.input_profile,
                    output_dir=local_input_dir,
                )
                input_key_prefix = f"{args.prefix}/inputs/{model.id}/{variant.slug}/"
                input_s3_uri = _s3_uri(args.bucket_name, input_key_prefix)
                upload_directory(local_input_dir, input_s3_uri)
                input_variants[variant.slug] = {
                    "inputs_s3_uri": input_s3_uri,
                    "input_profile": variant.input_profile,
                    "batch_size": variant.batch_size,
                }

        report_payload = {
            "model": asdict(model),
            "resolved_artifact": asdict(resolved),
            "inspection": asdict(inspection),
            "load_checks": checks,
            "status": status,
            "model_s3_uri": model_s3_uri,
            "input_variants": input_variants,
        }
        report_path = reports_dir / f"{model.id}.json"
        write_audit_report(report_path, report_payload)
        manifest["models"][model.id] = report_payload

    Path(args.output_manifest).write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
