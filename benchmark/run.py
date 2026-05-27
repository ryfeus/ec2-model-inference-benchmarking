from __future__ import annotations

import os
import sys
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import onnxruntime as ort
import psutil

from .metrics import summarize_latencies_ms, throughput_qps
from .s3_io import ScratchDir, download_file, download_prefix, upload_json
from .system_info import GpuMonitor, collect_system_info, detect_gpu_info


def getenv_int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value is not None else default


def requested_providers(execution_provider: str) -> list[str]:
    if execution_provider in {"cpu", "CPUExecutionProvider"}:
        return ["CPUExecutionProvider"]
    if execution_provider in {"cuda", "CUDAExecutionProvider"}:
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]
    raise ValueError(f"Unsupported execution provider: {execution_provider}")


def validate_provider(requested: str, available_providers: list[str]) -> None:
    if requested in {"cuda", "CUDAExecutionProvider"} and "CUDAExecutionProvider" not in available_providers:
        raise RuntimeError("CUDAExecutionProvider requested but not available")
    if requested in {"cpu", "CPUExecutionProvider"} and "CPUExecutionProvider" not in available_providers:
        raise RuntimeError("CPUExecutionProvider requested but not available")


def _npy_files(inputs_dir: Path) -> list[Path]:
    files = sorted(path for path in inputs_dir.rglob("*.npy") if path.is_file())
    if not files:
        raise FileNotFoundError(f"No .npy input files found under {inputs_dir}")
    return files


def _jsonl_records(inputs_dir: Path) -> list[dict[str, Any]]:
    files = sorted(path for path in inputs_dir.rglob("*.jsonl") if path.is_file())
    if not files:
        raise FileNotFoundError(f"No .jsonl input files found under {inputs_dir}")

    records: list[dict[str, Any]] = []
    for path in files:
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    if not records:
        raise ValueError(f"No JSONL records found under {inputs_dir}")
    return records


def _resize_batch(array: np.ndarray, batch_size: int) -> np.ndarray:
    if batch_size <= 1:
        return array
    if array.ndim == 0:
        return np.repeat(np.expand_dims(array, 0), batch_size, axis=0)
    if array.shape[0] == batch_size:
        return array
    if array.shape[0] == 1:
        return np.repeat(array, batch_size, axis=0)
    return np.repeat(array[:1], batch_size, axis=0)


def load_inputs(inputs_dir: Path, session: ort.InferenceSession, batch_size: int) -> dict[str, np.ndarray]:
    npy_files = _npy_files(inputs_dir)
    by_stem = {path.stem: path for path in npy_files}
    feed: dict[str, np.ndarray] = {}

    session_inputs = session.get_inputs()
    for index, input_meta in enumerate(session_inputs):
        path = by_stem.get(input_meta.name)
        if path is None:
            path = npy_files[min(index, len(npy_files) - 1)]
        feed[input_meta.name] = _resize_batch(np.load(path), batch_size)

    return feed


def timed_inference(session: ort.InferenceSession, input_feed: dict[str, np.ndarray]) -> float:
    start = perf_counter()
    session.run(None, input_feed)
    return (perf_counter() - start) * 1000.0


def _import_gliner2_onnx():
    try:
        from gliner2_onnx import GLiNER2ONNXRuntime
    except ImportError as exc:
        raise RuntimeError("gliner2-onnx is required for the gliner2-onnx runtime") from exc
    return GLiNER2ONNXRuntime


def load_gliner2_records(inputs_dir: Path) -> list[dict[str, Any]]:
    records = _jsonl_records(inputs_dir)
    for record in records:
        if "text" not in record or "labels" not in record:
            raise ValueError("Each GLiNER2 record must contain 'text' and 'labels'")
    return records


def timed_gliner2_inference(runtime: Any, records: list[dict[str, Any]]) -> float:
    start = perf_counter()
    for record in records:
        task = record.get("task", "extract_entities")
        threshold = float(record.get("threshold", 0.5))
        if task == "classify":
            runtime.classify(
                record["text"],
                list(record["labels"]),
                threshold=threshold,
                multi_label=bool(record.get("multi_label", False)),
            )
        else:
            runtime.extract_entities(
                record["text"],
                list(record["labels"]),
                threshold=threshold,
            )
    return (perf_counter() - start) * 1000.0


def execution_provider_used_for_gliner2(runtime: Any, fallback: list[str]) -> list[str]:
    encoder = getattr(runtime, "encoder", None)
    if encoder is not None and hasattr(encoder, "get_providers"):
        return list(encoder.get_providers())
    return fallback


def build_base_result() -> dict[str, Any]:
    execution_provider = os.getenv("EXECUTION_PROVIDER", os.getenv("DEFAULT_EXECUTION_PROVIDER", "cpu"))
    input_profile = os.getenv("INPUT_PROFILE_JSON")
    return {
        "run_id": os.getenv("RUN_ID"),
        "model_id": os.getenv("MODEL_ID"),
        "runtime": os.getenv("RUNTIME", "ort"),
        "task": os.getenv("MODEL_TASK"),
        "family": os.getenv("MODEL_FAMILY"),
        "model_s3_uri": os.getenv("MODEL_S3_URI"),
        "inputs_s3_uri": os.getenv("INPUTS_S3_URI"),
        "output_s3_uri": os.getenv("OUTPUT_S3_URI"),
        "instance_type": os.getenv("INSTANCE_TYPE"),
        "arch": os.getenv("ARCH"),
        "accelerator": os.getenv("ACCELERATOR"),
        "execution_provider_requested": execution_provider,
        "execution_provider_used": None,
        "vcpus_requested": getenv_int("VCPUS_REQUESTED", 0),
        "memory_mib_requested": getenv_int("MEMORY_MIB_REQUESTED", 0),
        "gpu_count_requested": getenv_int("GPU_COUNT_REQUESTED", 0),
        "batch_size": getenv_int("BATCH_SIZE", 1),
        "concurrency": getenv_int("CONCURRENCY", 1),
        "warmup_iterations": getenv_int("WARMUP_ITERATIONS", 20),
        "benchmark_iterations": getenv_int("BENCHMARK_ITERATIONS", 200),
        "input_profile": json.loads(input_profile) if input_profile else {},
        "model_load_seconds": None,
        "total_benchmark_seconds": None,
        "latency_ms": {"p50": None, "p90": None, "p95": None, "p99": None, "mean": None},
        "throughput_qps": None,
        "memory": {"rss_mb": None},
        "cpu": {"process_cpu_percent": None},
        "gpu": detect_gpu_info() if execution_provider in {"cuda", "CUDAExecutionProvider"} else {
            "available": False,
            "name": None,
            "utilization_percent_avg": None,
            "memory_used_mb_max": None,
        },
        "system": None,
        "status": "failed",
        "error": None,
    }


def upload_if_possible(result: dict[str, Any]) -> None:
    output_s3_uri = result.get("output_s3_uri")
    if output_s3_uri:
        upload_json(output_s3_uri, result)


def main() -> int:
    result = build_base_result()
    monitor: GpuMonitor | None = None

    try:
        model_s3_uri = result["model_s3_uri"]
        inputs_s3_uri = result["inputs_s3_uri"]
        if not model_s3_uri or not inputs_s3_uri:
            raise ValueError("MODEL_S3_URI and INPUTS_S3_URI are required")

        runtime_name = result["runtime"]
        execution_provider = result["execution_provider_requested"]
        batch_size = result["batch_size"]
        concurrency = result["concurrency"]
        warmup_iterations = result["warmup_iterations"]
        benchmark_iterations = result["benchmark_iterations"]

        if concurrency <= 0 or batch_size <= 0 or warmup_iterations < 0 or benchmark_iterations <= 0:
            raise ValueError("Batch size, concurrency, and benchmark iterations must be positive")

        with ScratchDir() as scratch:
            inputs_dir = download_prefix(inputs_s3_uri, scratch.path / "inputs")
            available_providers = list(ort.get_available_providers())
            validate_provider(execution_provider, available_providers)

            if runtime_name == "gliner2-onnx":
                GLiNER2ONNXRuntime = _import_gliner2_onnx()
                model_dir = download_prefix(model_s3_uri, scratch.path / "model")
                model_load_start = perf_counter()
                runtime = GLiNER2ONNXRuntime(
                    model_dir,
                    providers=requested_providers(execution_provider),
                )
                result["model_load_seconds"] = perf_counter() - model_load_start
                result["execution_provider_used"] = execution_provider_used_for_gliner2(
                    runtime,
                    requested_providers(execution_provider),
                )
                result["system"] = collect_system_info(ort)
                records = load_gliner2_records(inputs_dir)

                for _ in range(warmup_iterations):
                    timed_gliner2_inference(runtime, records)
            else:
                model_path = download_file(model_s3_uri, scratch.path / "model")
                model_load_start = perf_counter()
                session = ort.InferenceSession(str(model_path), providers=requested_providers(execution_provider))
                result["model_load_seconds"] = perf_counter() - model_load_start
                result["execution_provider_used"] = session.get_providers()
                result["system"] = collect_system_info(ort)
                input_feed = load_inputs(inputs_dir, session, batch_size)

                for _ in range(warmup_iterations):
                    session.run(None, input_feed)

            process = psutil.Process()
            process.cpu_percent(interval=None)
            if execution_provider in {"cuda", "CUDAExecutionProvider"}:
                monitor = GpuMonitor()
                monitor.start()

            latencies_ms: list[float] = []
            total_requests = 0
            benchmark_start = perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as executor:
                remaining = benchmark_iterations
                while remaining > 0:
                    request_count = min(concurrency, remaining)
                    if runtime_name == "gliner2-onnx":
                        futures = [executor.submit(timed_gliner2_inference, runtime, records) for _ in range(request_count)]
                    else:
                        futures = [executor.submit(timed_inference, session, input_feed) for _ in range(request_count)]
                    for future in as_completed(futures):
                        latencies_ms.append(future.result())
                    total_requests += request_count
                    remaining -= request_count

            benchmark_seconds = perf_counter() - benchmark_start
            if monitor is not None:
                monitor.stop()
                result["gpu"] = monitor.snapshot()

            result["total_benchmark_seconds"] = benchmark_seconds
            result["latency_ms"] = summarize_latencies_ms(latencies_ms)
            result["throughput_qps"] = throughput_qps(total_requests, benchmark_seconds)
            result["memory"]["rss_mb"] = process.memory_info().rss / (1024 * 1024)
            result["cpu"]["process_cpu_percent"] = process.cpu_percent(interval=None)
            result["status"] = "success"
            result["error"] = None

        upload_if_possible(result)
        return 0
    except Exception as exc:
        if monitor is not None:
            monitor.stop()
            result["gpu"] = monitor.snapshot()
        if result.get("system") is None:
            result["system"] = {
                "platform": sys.platform,
                "python_version": sys.version.split()[0],
                "onnxruntime_version": getattr(ort, "__version__", "unknown"),
                "available_providers": list(ort.get_available_providers()),
            }
        result["error"] = str(exc)
        try:
            upload_if_possible(result)
        finally:
            print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
