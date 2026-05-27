from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Ec2Target:
    id: str
    priority: str
    instance_type: str
    arch: str
    processor_family: str
    accelerator: str
    image_tag: str
    aws_batch_gpu_count: int
    job_defaults: dict[str, int]
    workload_fit: list[str]
    gpu_name: str | None = None
    gpu_memory_gib: int | None = None


@dataclass(frozen=True)
class ModelConfig:
    id: str
    priority: str
    family: str
    task: str
    runtime: str
    source_type: str
    repo_id: str
    artifact_hint: str
    input_profile: dict[str, Any]
    benchmark_profile: dict[str, Any]
    fallback_repo_id: str | None = None
    fallback_artifact_hint: str | None = None
    python_package: str | None = None
    experimental_runtime: bool = False
    notes: str | None = None


@dataclass(frozen=True)
class BenchmarkMatrix:
    id: str
    description: str
    ec2_target_ids: list[str]
    model_ids: list[str]


def load_yaml_file(path: str | Path) -> dict[str, Any]:
    with Path(path).open() as handle:
        return yaml.safe_load(handle)


def load_ec2_targets(path: str | Path) -> dict[str, Ec2Target]:
    payload = load_yaml_file(path)
    return {
        item["id"]: Ec2Target(
            id=item["id"],
            priority=item["priority"],
            instance_type=item["instance_type"],
            arch=item["arch"],
            processor_family=item["processor_family"],
            accelerator=item["accelerator"],
            image_tag=item["image_tag"],
            aws_batch_gpu_count=int(item.get("aws_batch_gpu_count", 0)),
            job_defaults=dict(item["job_defaults"]),
            workload_fit=list(item.get("workload_fit", [])),
            gpu_name=item.get("gpu_name"),
            gpu_memory_gib=item.get("gpu_memory_gib"),
        )
        for item in payload["ec2_targets"]
    }


def load_models(path: str | Path) -> dict[str, ModelConfig]:
    payload = load_yaml_file(path)
    return {
        item["id"]: ModelConfig(
            id=item["id"],
            priority=item["priority"],
            family=item["family"],
            task=item["task"],
            runtime=item["runtime"],
            source_type=item["source_type"],
            repo_id=item["repo_id"],
            artifact_hint=item["artifact_hint"],
            fallback_repo_id=item.get("fallback_repo_id"),
            fallback_artifact_hint=item.get("fallback_artifact_hint"),
            input_profile=dict(item["input_profile"]),
            benchmark_profile=dict(item["benchmark_profile"]),
            python_package=item.get("python_package"),
            experimental_runtime=bool(item.get("experimental_runtime", False)),
            notes=item.get("notes"),
        )
        for item in payload["models"]
    }


def load_matrices(path: str | Path) -> dict[str, BenchmarkMatrix]:
    payload = load_yaml_file(path)
    return {
        matrix_id: BenchmarkMatrix(
            id=matrix_id,
            description=value["description"],
            ec2_target_ids=list(value["ec2_target_ids"]),
            model_ids=list(value["model_ids"]),
        )
        for matrix_id, value in payload["matrices"].items()
    }


def load_config_bundle(config_dir: str | Path) -> tuple[dict[str, Ec2Target], dict[str, ModelConfig], dict[str, BenchmarkMatrix]]:
    root = Path(config_dir)
    return (
        load_ec2_targets(root / "ec2_targets.yml"),
        load_models(root / "models.yml"),
        load_matrices(root / "benchmark_matrices.yml"),
    )
