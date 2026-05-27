from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import BenchmarkMatrix, ModelConfig


@dataclass(frozen=True)
class InputVariant:
    slug: str
    input_profile: dict[str, Any]
    batch_size: int


def variant_slug(profile: dict[str, Any]) -> str:
    parts: list[str] = []
    if "image_size" in profile:
        width, height = profile["image_size"]
        parts.append(f"img{width}x{height}")
    if "document_token_length" in profile:
        parts.append(f"doc{profile['document_token_length']}")
    if "schema_label_count" in profile:
        parts.append(f"labels{profile['schema_label_count']}")
    if "sequence_length" in profile:
        parts.append(f"seq{profile['sequence_length']}")
    if "query_length" in profile:
        parts.append(f"q{profile['query_length']}")
    if "passage_length" in profile:
        parts.append(f"p{profile['passage_length']}")
    if "candidate_count" in profile:
        parts.append(f"k{profile['candidate_count']}")
    if "batch_size" in profile:
        parts.append(f"bs{profile['batch_size']}")
    return "-".join(parts)


def expand_input_variants(model: ModelConfig) -> list[InputVariant]:
    profile = model.input_profile
    variants: list[InputVariant] = []

    if model.family == "vision":
        for batch_size in profile["batch_sizes"]:
            item = {
                "image_size": list(profile["image_size"]),
                "batch_size": int(batch_size),
            }
            variants.append(InputVariant(slug=variant_slug(item), input_profile=item, batch_size=int(batch_size)))
        return variants

    if model.family in {"text_encoder", "embedding"}:
        for sequence_length in profile["sequence_lengths"]:
            for batch_size in profile["batch_sizes"]:
                item = {
                    "sequence_length": int(sequence_length),
                    "batch_size": int(batch_size),
                }
                variants.append(InputVariant(slug=variant_slug(item), input_profile=item, batch_size=int(batch_size)))
        return variants

    if model.family == "reranker":
        for query_length in profile["query_lengths"]:
            for passage_length in profile["passage_lengths"]:
                for candidate_count in profile["candidate_counts"]:
                    for batch_size in profile["pair_batch_sizes"]:
                        item = {
                            "query_length": int(query_length),
                            "passage_length": int(passage_length),
                            "candidate_count": int(candidate_count),
                            "batch_size": int(batch_size),
                        }
                        variants.append(InputVariant(slug=variant_slug(item), input_profile=item, batch_size=int(batch_size)))
        return variants

    if model.family == "information_extraction":
        for document_token_length in profile["document_token_lengths"]:
            for schema_label_count in profile["schema_label_counts"]:
                for batch_size in profile["batch_sizes"]:
                    item = {
                        "document_token_length": int(document_token_length),
                        "schema_label_count": int(schema_label_count),
                        "batch_size": int(batch_size),
                    }
                    variants.append(InputVariant(slug=variant_slug(item), input_profile=item, batch_size=int(batch_size)))
        return variants

    raise ValueError(f"Unsupported Phase 1A model family: {model.family}")


def matrix_models(matrix: BenchmarkMatrix, models: dict[str, ModelConfig]) -> list[ModelConfig]:
    return [models[model_id] for model_id in matrix.model_ids]


def load_assets_manifest(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text())
