from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any

from benchmark.config import Ec2Target, ModelConfig, load_config_bundle
from benchmark.phase1a import InputVariant, expand_input_variants, load_assets_manifest


def parse_csv_arg(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def load_terraform_outputs(path: str) -> dict[str, Any]:
    raw = json.loads(Path(path).read_text())
    return {key: value["value"] for key, value in raw.items()}


def normalize_results_prefix(uri: str) -> str:
    return uri if uri.endswith("/") else f"{uri}/"


def sanitize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")


def bounded_job_name(parts: list[str], max_length: int = 128) -> str:
    base = "-".join(part for part in parts if part)
    if len(base) <= max_length:
        return base
    digest = hashlib.sha1(base.encode("utf-8")).hexdigest()[:10]
    trimmed = base[: max_length - len(digest) - 1].rstrip("-")
    return f"{trimmed}-{digest}"


def build_resource_requirements(target: dict[str, Any]) -> list[dict[str, str]]:
    requirements = [
        {"Type": "VCPU", "Value": str(target["job_vcpus"])},
        {"Type": "MEMORY", "Value": str(target["job_memory"])},
    ]
    if target.get("job_gpus", 0):
        requirements.append({"Type": "GPU", "Value": str(target["job_gpus"])})
    return requirements


def _cpu_job_definition(terraform_outputs: dict[str, Any], arch: str) -> str:
    if arch == "arm64":
        return terraform_outputs["cpu_arm64_job_definition_arn"]
    return terraform_outputs["cpu_x86_job_definition_arn"]


def _gliner2_cpu_job_definition(terraform_outputs: dict[str, Any], arch: str) -> str:
    if arch == "arm64":
        return terraform_outputs["gliner2_cpu_arm64_job_definition_arn"]
    return terraform_outputs["gliner2_cpu_x86_job_definition_arn"]


def _execution_provider(accelerator: str) -> str:
    return "CUDAExecutionProvider" if accelerator == "nvidia" else "CPUExecutionProvider"


def _legacy_execution_provider(accelerator: str) -> str:
    return "cuda" if accelerator == "nvidia" else "cpu"


def build_legacy_benchmark_items(
    terraform_outputs: dict[str, Any],
    model_s3_uri: str,
    inputs_s3_uri: str,
    results_prefix_s3_uri: str,
    targets: list[str],
    batch_sizes: list[int],
    concurrency_values: list[int],
    warmup_iterations: int,
    benchmark_iterations: int,
) -> list[dict[str, Any]]:
    benchmark_targets = terraform_outputs["benchmark_targets"]
    selected_targets = targets or list(benchmark_targets.keys())
    model_name = sanitize_name(PurePosixPath(model_s3_uri).stem)
    results_prefix = normalize_results_prefix(results_prefix_s3_uri)

    items: list[dict[str, Any]] = []
    for target_key in selected_targets:
        if target_key not in benchmark_targets:
            raise KeyError(f"Unknown benchmark target: {target_key}")
        target = benchmark_targets[target_key]
        accelerator = target["accelerator"]
        job_definition_arn = (
            terraform_outputs["gpu_cuda_job_definition_arn"]
            if accelerator == "nvidia"
            else _cpu_job_definition(terraform_outputs, target["arch"])
        )
        execution_provider = _legacy_execution_provider(accelerator)
        instance_slug = sanitize_name(target["instance_type"])

        for batch_size in batch_sizes:
            for concurrency in concurrency_values:
                output_name = f"{model_name}-{instance_slug}-bs{batch_size}-c{concurrency}.json"
                items.append(
                    {
                        "name": bounded_job_name([model_name, instance_slug, f"bs{batch_size}", f"c{concurrency}"]),
                        "jobQueueArn": target["job_queue_arn"],
                        "jobDefinitionArn": job_definition_arn,
                        "resourceRequirements": build_resource_requirements(target),
                        "modelS3Uri": model_s3_uri,
                        "inputsS3Uri": inputs_s3_uri,
                        "outputS3Uri": f"{results_prefix}{output_name}",
                        "executionProvider": execution_provider,
                        "instanceType": target["instance_type"],
                        "batchSize": str(batch_size),
                        "concurrency": str(concurrency),
                        "warmupIterations": str(warmup_iterations),
                        "benchmarkIterations": str(benchmark_iterations),
                        "targetKey": target_key,
                        "arch": target["arch"],
                        "accelerator": accelerator,
                        "runId": bounded_job_name([model_name, instance_slug, f"bs{batch_size}", f"c{concurrency}"]),
                        "runtime": "ort",
                        "modelId": model_name,
                        "modelFamily": "legacy",
                        "modelTask": "legacy",
                        "vcpusRequested": str(target["job_vcpus"]),
                        "memoryMiBRequested": str(target["job_memory"]),
                        "gpuCountRequested": str(target.get("job_gpus", 0)),
                        "inputProfileJson": json.dumps({"batch_size": batch_size}, sort_keys=True),
                    }
                )

    return items


def _matrix_targets(terraform_outputs: dict[str, Any], config_targets: dict[str, Ec2Target], selected: list[str]) -> list[tuple[str, Ec2Target, dict[str, Any]]]:
    terraform_targets = terraform_outputs["benchmark_targets"]
    target_ids = selected or list(terraform_targets.keys())
    rows: list[tuple[str, Ec2Target, dict[str, Any]]] = []
    for target_id in target_ids:
        rows.append((target_id, config_targets[target_id], terraform_targets[target_id]))
    return rows


def _variant_slug_from_profile(manifest: dict[str, Any], model: ModelConfig, variant: InputVariant) -> dict[str, Any]:
    model_manifest = manifest["models"][model.id]
    try:
        return model_manifest["input_variants"][variant.slug]
    except KeyError as exc:
        raise KeyError(f"Missing staged input variant {variant.slug} for {model.id}") from exc


def _cpu_workload_tokens(model: ModelConfig, variant: InputVariant, concurrency: int) -> int | None:
    if model.family in {"text_encoder", "embedding"}:
        sequence_length = int(variant.input_profile["sequence_length"])
        return sequence_length * int(variant.batch_size) * concurrency
    if model.family == "reranker":
        query_length = int(variant.input_profile["query_length"])
        passage_length = int(variant.input_profile["passage_length"])
        return (query_length + passage_length) * int(variant.batch_size) * concurrency
    return None


def _should_emit_matrix_item(target: Ec2Target, model: ModelConfig, variant: InputVariant, concurrency: int) -> bool:
    if target.accelerator != "cpu":
        return True

    token_volume = _cpu_workload_tokens(model, variant, concurrency)
    if token_volume is None:
        return True

    if token_volume > 32768:
        return False

    return True


def build_matrix_benchmark_items(
    terraform_outputs: dict[str, Any],
    config_targets: dict[str, Ec2Target],
    models: dict[str, ModelConfig],
    matrix_model_ids: list[str],
    assets_manifest: dict[str, Any],
    results_prefix_s3_uri: str,
    selected_targets: list[str],
) -> list[dict[str, Any]]:
    results_prefix = normalize_results_prefix(results_prefix_s3_uri)
    items: list[dict[str, Any]] = []

    for target_id, target, terraform_target in _matrix_targets(terraform_outputs, config_targets, selected_targets):
        execution_provider = _execution_provider(target.accelerator)
        instance_slug = sanitize_name(target.instance_type)

        for model_id in matrix_model_ids:
            model = models[model_id]
            model_manifest = assets_manifest["models"][model.id]
            if model_manifest["status"] != "supported":
                continue

            if model.runtime == "gliner2-onnx":
                job_definition_arn = (
                    terraform_outputs["gliner2_gpu_cuda_job_definition_arn"]
                    if target.accelerator == "nvidia"
                    else _gliner2_cpu_job_definition(terraform_outputs, target.arch)
                )
            else:
                job_definition_arn = (
                    terraform_outputs["gpu_cuda_job_definition_arn"]
                    if target.accelerator == "nvidia"
                    else _cpu_job_definition(terraform_outputs, target.arch)
                )

            for variant in expand_input_variants(model):
                variant_manifest = _variant_slug_from_profile(assets_manifest, model, variant)
                for concurrency in model.benchmark_profile["concurrency"]:
                    if not _should_emit_matrix_item(target, model, variant, int(concurrency)):
                        continue
                    run_id = bounded_job_name([model.id, instance_slug, variant.slug, f"c{concurrency}"])
                    output_name = f"{run_id}.json"
                    items.append(
                        {
                            "name": run_id,
                            "runId": run_id,
                            "modelId": model.id,
                            "runtime": model.runtime,
                            "modelFamily": model.family,
                            "modelTask": model.task,
                            "jobQueueArn": terraform_target["job_queue_arn"],
                            "jobDefinitionArn": job_definition_arn,
                            "resourceRequirements": build_resource_requirements(terraform_target),
                            "modelS3Uri": model_manifest["model_s3_uri"],
                            "inputsS3Uri": variant_manifest["inputs_s3_uri"],
                            "outputS3Uri": f"{results_prefix}{output_name}",
                            "executionProvider": execution_provider,
                            "instanceType": target.instance_type,
                            "arch": target.arch,
                            "accelerator": target.accelerator,
                            "batchSize": str(variant.batch_size),
                            "concurrency": str(concurrency),
                            "warmupIterations": str(model.benchmark_profile["warmup_iterations"]),
                            "benchmarkIterations": str(model.benchmark_profile["measurement_iterations"]),
                            "targetKey": target_id,
                            "vcpusRequested": str(terraform_target["job_vcpus"]),
                            "memoryMiBRequested": str(terraform_target["job_memory"]),
                            "gpuCountRequested": str(terraform_target.get("job_gpus", 0)),
                            "inputProfileJson": json.dumps(variant.input_profile, sort_keys=True),
                        }
                    )
    return items


def build_execution_input(**kwargs: Any) -> dict[str, Any]:
    if kwargs.get("assets_manifest") is not None:
        return {
            "benchmarks": build_matrix_benchmark_items(
                terraform_outputs=kwargs["terraform_outputs"],
                config_targets=kwargs["config_targets"],
                models=kwargs["models"],
                matrix_model_ids=kwargs["matrix_model_ids"],
                assets_manifest=kwargs["assets_manifest"],
                results_prefix_s3_uri=kwargs["results_prefix_s3_uri"],
                selected_targets=kwargs["selected_targets"],
            )
        }
    return {
        "benchmarks": build_legacy_benchmark_items(
            terraform_outputs=kwargs["terraform_outputs"],
            model_s3_uri=kwargs["model_s3_uri"],
            inputs_s3_uri=kwargs["inputs_s3_uri"],
            results_prefix_s3_uri=kwargs["results_prefix_s3_uri"],
            targets=kwargs["targets"],
            batch_sizes=kwargs["batch_sizes"],
            concurrency_values=kwargs["concurrency_values"],
            warmup_iterations=kwargs["warmup_iterations"],
            benchmark_iterations=kwargs["benchmark_iterations"],
        )
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Step Functions execution input for benchmark matrix runs.")
    parser.add_argument("--terraform-output", required=True)
    parser.add_argument("--output", required=True)

    parser.add_argument("--model-s3-uri")
    parser.add_argument("--inputs-s3-uri")
    parser.add_argument("--results-prefix-s3-uri", required=True)
    parser.add_argument("--targets", default="")
    parser.add_argument("--batch-sizes")
    parser.add_argument("--concurrency-values")
    parser.add_argument("--warmup-iterations", type=int, default=20)
    parser.add_argument("--benchmark-iterations", type=int, default=200)

    parser.add_argument("--config-dir")
    parser.add_argument("--matrix-id")
    parser.add_argument("--assets-manifest")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    terraform_outputs = load_terraform_outputs(args.terraform_output)

    if args.matrix_id:
        if not args.config_dir or not args.assets_manifest:
            raise ValueError("--config-dir and --assets-manifest are required with --matrix-id")
        config_targets, models, matrices = load_config_bundle(args.config_dir)
        matrix = matrices[args.matrix_id]
        execution_input = build_execution_input(
            terraform_outputs=terraform_outputs,
            config_targets=config_targets,
            models=models,
            matrix_model_ids=matrix.model_ids,
            assets_manifest=load_assets_manifest(args.assets_manifest),
            results_prefix_s3_uri=args.results_prefix_s3_uri,
            selected_targets=parse_csv_arg(args.targets) or matrix.ec2_target_ids,
        )
    else:
        if not args.model_s3_uri or not args.inputs_s3_uri or not args.batch_sizes or not args.concurrency_values:
            raise ValueError("Legacy mode requires model/input URIs plus batch and concurrency values")
        execution_input = build_execution_input(
            terraform_outputs=terraform_outputs,
            model_s3_uri=args.model_s3_uri,
            inputs_s3_uri=args.inputs_s3_uri,
            results_prefix_s3_uri=args.results_prefix_s3_uri,
            targets=parse_csv_arg(args.targets),
            batch_sizes=[int(value) for value in parse_csv_arg(args.batch_sizes)],
            concurrency_values=[int(value) for value in parse_csv_arg(args.concurrency_values)],
            warmup_iterations=args.warmup_iterations,
            benchmark_iterations=args.benchmark_iterations,
        )

    Path(args.output).write_text(json.dumps(execution_input, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
