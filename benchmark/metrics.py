from __future__ import annotations

from pathlib import PurePosixPath
from statistics import fmean
from typing import Any
import json


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    if pct <= 0:
        return min(values)
    if pct >= 100:
        return max(values)

    ordered = sorted(values)
    position = (len(ordered) - 1) * (pct / 100.0)
    lower_index = int(position)
    upper_index = min(lower_index + 1, len(ordered) - 1)
    lower_value = ordered[lower_index]
    upper_value = ordered[upper_index]
    weight = position - lower_index
    return lower_value + (upper_value - lower_value) * weight


def summarize_latencies_ms(latencies_ms: list[float]) -> dict[str, float | None]:
    if not latencies_ms:
        return {"p50": None, "p90": None, "p95": None, "p99": None, "mean": None}

    return {
        "p50": percentile(latencies_ms, 50),
        "p90": percentile(latencies_ms, 90),
        "p95": percentile(latencies_ms, 95),
        "p99": percentile(latencies_ms, 99),
        "mean": fmean(latencies_ms),
    }


def throughput_qps(total_requests: int, total_seconds: float) -> float | None:
    if total_requests <= 0 or total_seconds <= 0:
        return None
    return total_requests / total_seconds


def estimated_cost_per_1m_inferences(hourly_usd: float, throughput_qps_value: float) -> float | None:
    if hourly_usd <= 0 or throughput_qps_value <= 0:
        return None
    return hourly_usd / (throughput_qps_value * 3600.0) * 1_000_000


def model_name_from_uri(model_s3_uri: str | None) -> str | None:
    if not model_s3_uri:
        return None
    return PurePosixPath(model_s3_uri).stem


def _join_providers(value: Any) -> str | None:
    if isinstance(value, list):
        return ",".join(str(item) for item in value)
    if value is None:
        return None
    return str(value)


def _json_string(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, sort_keys=True)


def flatten_result(result: dict[str, Any], instance_prices: dict[str, float] | None = None) -> dict[str, Any]:
    latency = result.get("latency_ms") or {}
    memory = result.get("memory") or {}
    cpu = result.get("cpu") or {}
    gpu = result.get("gpu") or {}
    system = result.get("system") or {}

    throughput_value = result.get("throughput_qps")
    instance_type = result.get("instance_type")
    hourly_usd = None
    if instance_prices and instance_type in instance_prices:
        hourly_usd = instance_prices[instance_type]

    return {
        "run_id": result.get("run_id"),
        "status": result.get("status"),
        "error": result.get("error"),
        "model_id": result.get("model_id"),
        "runtime": result.get("runtime"),
        "task": result.get("task"),
        "family": result.get("family"),
        "model_name": model_name_from_uri(result.get("model_s3_uri")),
        "model_s3_uri": result.get("model_s3_uri"),
        "inputs_s3_uri": result.get("inputs_s3_uri"),
        "output_s3_uri": result.get("output_s3_uri"),
        "instance_type": instance_type,
        "arch": result.get("arch"),
        "accelerator": result.get("accelerator"),
        "execution_provider_requested": result.get("execution_provider_requested"),
        "execution_provider_used": _join_providers(result.get("execution_provider_used")),
        "vcpus_requested": result.get("vcpus_requested"),
        "memory_mib_requested": result.get("memory_mib_requested"),
        "gpu_count_requested": result.get("gpu_count_requested"),
        "input_profile_json": _json_string(result.get("input_profile")),
        "batch_size": result.get("batch_size"),
        "concurrency": result.get("concurrency"),
        "warmup_iterations": result.get("warmup_iterations"),
        "benchmark_iterations": result.get("benchmark_iterations"),
        "model_load_seconds": result.get("model_load_seconds"),
        "total_benchmark_seconds": result.get("total_benchmark_seconds"),
        "latency_p50_ms": latency.get("p50"),
        "latency_p90_ms": latency.get("p90"),
        "latency_p95_ms": latency.get("p95"),
        "latency_p99_ms": latency.get("p99"),
        "latency_mean_ms": latency.get("mean"),
        "throughput_qps": throughput_value,
        "memory_rss_mb": memory.get("rss_mb"),
        "cpu_process_cpu_percent": cpu.get("process_cpu_percent"),
        "gpu_available": gpu.get("available"),
        "gpu_name": gpu.get("name"),
        "gpu_utilization_percent_avg": gpu.get("utilization_percent_avg"),
        "gpu_memory_used_mb_max": gpu.get("memory_used_mb_max"),
        "system_platform": system.get("platform"),
        "system_python_version": system.get("python_version"),
        "system_onnxruntime_version": system.get("onnxruntime_version"),
        "system_available_providers": _join_providers(system.get("available_providers")),
        "instance_hourly_usd": hourly_usd,
        "estimated_cost_per_1m_inferences": (
            estimated_cost_per_1m_inferences(hourly_usd, throughput_value)
            if hourly_usd is not None and throughput_value
            else None
        ),
    }
