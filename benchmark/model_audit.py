from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .config import ModelConfig

TOKENIZER_ALLOW_PATTERNS = [
    "*.json",
    "*.txt",
    "*.model",
    "*.vocab",
    "tokenizer*",
    "vocab*",
    "merges*",
    "*.onnx",
]


def _import_hf_hub():
    try:
        from huggingface_hub import hf_hub_download, list_repo_files, snapshot_download
    except ImportError as exc:
        raise RuntimeError("huggingface_hub is required for model staging") from exc
    return hf_hub_download, list_repo_files, snapshot_download


def _import_onnx():
    try:
        import onnx
    except ImportError as exc:
        raise RuntimeError("onnx is required for model inspection") from exc
    return onnx


def _import_onnxruntime():
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise RuntimeError("onnxruntime is required for model load checks") from exc
    return ort


@dataclass(frozen=True)
class ResolvedArtifact:
    repo_id: str
    artifact_path: str
    local_repo_dir: str
    local_model_path: str
    source: str


@dataclass(frozen=True)
class ModelInspection:
    file_size_bytes: int
    ir_version: int
    opset_imports: list[dict[str, Any]]
    uses_external_data: bool
    inputs: list[dict[str, Any]]
    outputs: list[dict[str, Any]]


def _matched_repo_file(repo_id: str, artifact_hint: str) -> str | None:
    _, list_repo_files, _ = _import_hf_hub()
    repo_files = list_repo_files(repo_id, repo_type="model")
    exact_matches = [path for path in repo_files if path == artifact_hint]
    if exact_matches:
        return exact_matches[0]
    wildcard_matches = sorted(path for path in repo_files if fnmatch.fnmatch(path, artifact_hint))
    return wildcard_matches[0] if wildcard_matches else None


def resolve_model_artifact(model: ModelConfig, destination_dir: Path) -> ResolvedArtifact:
    hf_hub_download, _, snapshot_download = _import_hf_hub()
    destination_dir.mkdir(parents=True, exist_ok=True)

    candidates = [
        (model.repo_id, model.artifact_hint, "primary"),
    ]
    if model.fallback_repo_id and model.fallback_artifact_hint:
        candidates.append((model.fallback_repo_id, model.fallback_artifact_hint, "fallback"))

    for repo_id, artifact_hint, source in candidates:
        matched = _matched_repo_file(repo_id, artifact_hint)
        if matched is None:
            continue

        local_repo_dir = Path(
            snapshot_download(
                repo_id=repo_id,
                repo_type="model",
                allow_patterns=TOKENIZER_ALLOW_PATTERNS,
                local_dir=destination_dir / repo_id.replace("/", "__"),
                local_dir_use_symlinks=False,
            )
        )
        local_model_path = Path(hf_hub_download(repo_id=repo_id, repo_type="model", filename=matched, local_dir=local_repo_dir))
        return ResolvedArtifact(
            repo_id=repo_id,
            artifact_path=matched,
            local_repo_dir=str(local_repo_dir),
            local_model_path=str(local_model_path),
            source=source,
        )

    raise FileNotFoundError(f"Could not resolve artifact for {model.id}")


def inspect_onnx_model(model_path: str | Path) -> ModelInspection:
    onnx = _import_onnx()
    payload = onnx.load(str(model_path), load_external_data=False)

    def value_info_to_dict(value_info: Any) -> dict[str, Any]:
        tensor_type = value_info.type.tensor_type
        shape = []
        for dim in tensor_type.shape.dim:
            if dim.HasField("dim_value"):
                shape.append(dim.dim_value)
            elif dim.HasField("dim_param"):
                shape.append(dim.dim_param)
            else:
                shape.append(None)
        return {
            "name": value_info.name,
            "elem_type": tensor_type.elem_type,
            "shape": shape,
        }

    uses_external_data = any(
        initializer.data_location == onnx.TensorProto.EXTERNAL
        for initializer in payload.graph.initializer
    )

    return ModelInspection(
        file_size_bytes=Path(model_path).stat().st_size,
        ir_version=int(payload.ir_version),
        opset_imports=[
            {"domain": item.domain or "", "version": int(item.version)}
            for item in payload.opset_import
        ],
        uses_external_data=uses_external_data,
        inputs=[value_info_to_dict(value) for value in payload.graph.input],
        outputs=[value_info_to_dict(value) for value in payload.graph.output],
    )


def provider_load_check(model_path: str | Path, providers: list[str]) -> dict[str, Any]:
    ort = _import_onnxruntime()
    try:
        session = ort.InferenceSession(str(model_path), providers=providers)
    except Exception as exc:
        return {"status": "failed", "error": str(exc)}
    return {"status": "supported", "providers": session.get_providers()}


def docker_load_check(
    model_path: str | Path,
    image: str,
    providers: list[str],
    python_bin: str = "python",
    *,
    platform: str | None = None,
    required_available_provider: str | None = None,
) -> dict[str, Any]:
    if shutil.which("docker") is None:
        return {"status": "manual_review", "error": "docker not available"}

    model_path = Path(model_path).resolve()
    if not model_path.exists():
        return {"status": "failed", "error": f"model path does not exist: {model_path}"}

    if os.uname().sysname == "Darwin" and not str(model_path).startswith(str(Path.cwd().resolve())):
        return {
            "status": "manual_review",
            "error": (
                "model path is outside the repository workspace, which Docker Desktop on macOS "
                "may refuse to mount"
            ),
        }

    provider_json = json.dumps(providers)
    python_code = [
        "import json, onnxruntime as ort",
        "available = ort.get_available_providers()",
        (
            f"session = ort.InferenceSession('/model/model.onnx', "
            f"providers=json.loads({provider_json!r}))"
        ),
        "print(json.dumps({'providers': session.get_providers(), 'available_providers': available}))",
    ]
    if required_available_provider is not None:
        python_code.insert(
            1,
            (
                f"required_provider = {required_available_provider!r}; "
                "available = ort.get_available_providers(); "
                "assert required_provider in available, "
                "f'{required_provider} not available in image: {available}'"
            ),
        )
    command = [
        "docker",
        "run",
        "--rm",
    ]
    if platform is not None:
        command.extend(["--platform", platform])
    command.extend([
        "-v",
        f"{model_path}:/model/model.onnx:ro",
        image,
        python_bin,
        "-c",
        "; ".join(python_code),
    ])
    try:
        completed = subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        return {"status": "failed", "error": (exc.stderr or exc.stdout).strip()}
    stdout_lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if not stdout_lines:
        return {"status": "failed", "error": "docker_load_check produced no output"}
    try:
        payload = json.loads(stdout_lines[-1])
    except json.JSONDecodeError:
        return {
            "status": "failed",
            "error": f"unexpected docker_load_check output: {completed.stdout.strip()}",
        }
    return {
        "status": "supported",
        "providers": payload.get("providers", []),
        "available_providers": payload.get("available_providers", []),
    }


def write_audit_report(path: str | Path, payload: dict[str, Any]) -> None:
    serializable = json.loads(json.dumps(payload, default=lambda value: asdict(value)))
    Path(path).write_text(json.dumps(serializable, indent=2, sort_keys=True))
