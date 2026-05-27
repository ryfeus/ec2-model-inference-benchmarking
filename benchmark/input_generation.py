from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import ModelConfig

TEXT_SAMPLES = [
    "OpenAI builds tools that help engineers move faster.",
    "The quick brown fox jumps over the lazy dog.",
    "ONNX Runtime enables portable inference across hardware backends.",
]

RERANK_QUERY = "What instance type gives the best ONNX inference throughput?"
RERANK_PASSAGES = [
    "GPU instances typically improve throughput for larger encoder models.",
    "Graviton can be cost effective for some CPU inference workloads.",
    "Batch job definitions should match runtime and architecture requirements.",
]

GLINER2_DOCUMENTS = [
    "OpenAI signed a cloud agreement with Azure for additional inference capacity in Seattle.",
    "The finance team approved a 12 month enterprise contract for a new analytics platform.",
    "Customer support escalated a privacy incident involving account deletion and billing records.",
]


def _import_numpy():
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("numpy is required for input generation") from exc
    return np


def _import_onnxruntime():
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise RuntimeError("onnxruntime is required for input generation") from exc
    return ort


def _import_transformers():
    try:
        from transformers import AutoTokenizer
    except ImportError as exc:
        raise RuntimeError("transformers is required for text input generation") from exc
    return AutoTokenizer


def _shape_with_batch(shape: list[Any], batch_size: int, image_size: list[int] | None = None) -> list[int]:
    resolved: list[int] = []
    for index, dim in enumerate(shape):
        if isinstance(dim, int) and dim > 0:
            resolved.append(dim)
            continue

        if index == 0:
            resolved.append(batch_size)
        elif image_size and index == len(shape) - 1:
            resolved.append(int(image_size[1]))
        elif image_size and index == len(shape) - 2:
            resolved.append(int(image_size[0]))
        elif index == 1 and len(shape) == 2:
            resolved.append(128)
        else:
            resolved.append(1)
    return resolved


def _resolve_vision_shape(shape: list[Any], batch_size: int, image_size: list[int]) -> list[int]:
    height = int(image_size[0])
    width = int(image_size[1])
    resolved: list[int | None] = []

    for index, dim in enumerate(shape):
        if isinstance(dim, int) and dim > 0:
            resolved.append(dim)
            continue

        dim_name = dim.lower() if isinstance(dim, str) else ""
        if index == 0 or "batch" in dim_name:
            resolved.append(batch_size)
        elif "channel" in dim_name or dim_name in {"c", "num_channels"}:
            resolved.append(3)
        elif "height" in dim_name or dim_name == "h":
            resolved.append(height)
        elif "width" in dim_name or dim_name == "w":
            resolved.append(width)
        else:
            resolved.append(None)

    if len(shape) == 4:
        if resolved[0] is None:
            resolved[0] = batch_size
        if resolved[1] is None:
            resolved[1] = 3
        if resolved[2] is None:
            resolved[2] = height
        if resolved[3] is None:
            resolved[3] = width

    return [value if value is not None else 1 for value in resolved]


def _numpy_dtype(type_name: str) -> Any:
    np = _import_numpy()
    mapping = {
        "tensor(float)": np.float32,
        "tensor(float16)": np.float16,
        "tensor(double)": np.float64,
        "tensor(int64)": np.int64,
        "tensor(int32)": np.int32,
        "tensor(int16)": np.int16,
        "tensor(int8)": np.int8,
        "tensor(uint8)": np.uint8,
        "tensor(bool)": np.bool_,
    }
    if type_name not in mapping:
        raise ValueError(f"Unsupported tensor type for sample generation: {type_name}")
    return mapping[type_name]


def _session_inputs(model_path: str | Path) -> list[Any]:
    ort = _import_onnxruntime()
    session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
    return session.get_inputs()


def _write_input_bundle(output_dir: Path, arrays: dict[str, Any], input_profile: dict[str, Any]) -> None:
    np = _import_numpy()
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, array in arrays.items():
        np.save(output_dir / f"{name}.npy", array)
    (output_dir / "metadata.json").write_text(json.dumps({"input_profile": input_profile}, indent=2, sort_keys=True))


def _write_jsonl_bundle(output_dir: Path, records: list[dict[str, Any]], input_profile: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "records.jsonl").open("w") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True))
            handle.write("\n")
    (output_dir / "metadata.json").write_text(json.dumps({"input_profile": input_profile}, indent=2, sort_keys=True))


def generate_inputs_for_variant(model: ModelConfig, model_repo_dir: str | Path, model_path: str | Path, variant: dict[str, Any], output_dir: str | Path) -> None:
    output_path = Path(output_dir)

    if model.family == "vision":
        _generate_vision_inputs(model_path, variant, output_path)
        return
    if model.family in {"text_encoder", "embedding"}:
        _generate_text_inputs(model_repo_dir, model_path, variant, output_path)
        return
    if model.family == "reranker":
        _generate_reranker_inputs(model_repo_dir, model_path, variant, output_path)
        return
    if model.family == "information_extraction":
        _generate_gliner2_inputs(variant, output_path)
        return
    raise ValueError(f"Unsupported Phase 1A model family: {model.family}")


def _generate_vision_inputs(model_path: str | Path, variant: dict[str, Any], output_dir: Path) -> None:
    np = _import_numpy()
    arrays: dict[str, Any] = {}
    for input_meta in _session_inputs(model_path):
        resolved_shape = _resolve_vision_shape(
            list(input_meta.shape),
            int(variant["batch_size"]),
            list(variant["image_size"]),
        )
        dtype = _numpy_dtype(input_meta.type)
        if dtype in {np.float16, np.float32, np.float64}:
            arrays[input_meta.name] = np.full(resolved_shape, 0.5, dtype=dtype)
        else:
            arrays[input_meta.name] = np.zeros(resolved_shape, dtype=dtype)
    _write_input_bundle(output_dir, arrays, variant)


def _generate_text_inputs(model_repo_dir: str | Path, model_path: str | Path, variant: dict[str, Any], output_dir: Path) -> None:
    np = _import_numpy()
    AutoTokenizer = _import_transformers()
    tokenizer = AutoTokenizer.from_pretrained(str(model_repo_dir))
    batch_size = int(variant["batch_size"])
    sequence_length = int(variant["sequence_length"])
    texts = [TEXT_SAMPLES[index % len(TEXT_SAMPLES)] for index in range(batch_size)]
    encoded = tokenizer(
        texts,
        padding="max_length",
        truncation=True,
        max_length=sequence_length,
        return_tensors="np",
    )

    arrays: dict[str, Any] = {}
    reference_shape = encoded["input_ids"].shape
    for input_meta in _session_inputs(model_path):
        if input_meta.name in encoded:
            arrays[input_meta.name] = encoded[input_meta.name]
            continue

        dtype = _numpy_dtype(input_meta.type)
        arrays[input_meta.name] = np.zeros(reference_shape, dtype=dtype)

    _write_input_bundle(output_dir, arrays, variant)


def _generate_reranker_inputs(model_repo_dir: str | Path, model_path: str | Path, variant: dict[str, Any], output_dir: Path) -> None:
    np = _import_numpy()
    AutoTokenizer = _import_transformers()
    tokenizer = AutoTokenizer.from_pretrained(str(model_repo_dir))
    batch_size = int(variant["batch_size"])
    max_length = int(variant["query_length"]) + int(variant["passage_length"])
    queries = [RERANK_QUERY for _ in range(batch_size)]
    passages = [RERANK_PASSAGES[index % len(RERANK_PASSAGES)] for index in range(batch_size)]
    encoded = tokenizer(
        queries,
        passages,
        padding="max_length",
        truncation=True,
        max_length=max_length,
        return_tensors="np",
    )

    arrays: dict[str, Any] = {}
    reference_shape = encoded["input_ids"].shape
    for input_meta in _session_inputs(model_path):
        if input_meta.name in encoded:
            arrays[input_meta.name] = encoded[input_meta.name]
            continue
        dtype = _numpy_dtype(input_meta.type)
        arrays[input_meta.name] = np.zeros(reference_shape, dtype=dtype)

    _write_input_bundle(output_dir, arrays, variant)


def _document_with_target_length(seed_text: str, document_token_length: int) -> str:
    words = seed_text.split()
    if len(words) >= document_token_length:
        return " ".join(words[:document_token_length])

    expanded = list(words)
    while len(expanded) < document_token_length:
        expanded.extend(words)
    return " ".join(expanded[:document_token_length])


def _generate_gliner2_inputs(variant: dict[str, Any], output_dir: Path) -> None:
    batch_size = int(variant["batch_size"])
    document_token_length = int(variant["document_token_length"])
    schema_label_count = int(variant["schema_label_count"])
    labels = [f"label_{index:02d}" for index in range(1, schema_label_count + 1)]

    records = []
    for index in range(batch_size):
        seed_text = GLINER2_DOCUMENTS[index % len(GLINER2_DOCUMENTS)]
        records.append(
            {
                "text": _document_with_target_length(seed_text, document_token_length),
                "labels": labels,
                "threshold": 0.5,
                "task": "extract_entities",
            }
        )

    _write_jsonl_bundle(output_dir, records, variant)
