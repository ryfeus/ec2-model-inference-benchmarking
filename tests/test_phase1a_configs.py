from benchmark.config import load_config_bundle
from benchmark.input_generation import _resolve_vision_shape
from benchmark.phase1a import expand_input_variants


def test_config_bundle_contains_all_phase1a_targets() -> None:
    targets, models, matrices = load_config_bundle("configs")

    assert set(targets) == {
        "c8a_xlarge",
        "c8g_xlarge",
        "c8i_xlarge",
        "g4dn_xlarge",
        "g5_xlarge",
        "g6_xlarge",
    }
    assert "p1a_smoke" in matrices
    assert "p1a_full" in matrices
    assert "p1b_gliner2_smoke" in matrices
    assert "vision_mobilenetv2_12" in models
    assert "ie_gliner2_multi_v1_onnx_experimental" in models


def test_expand_input_variants_for_text_model() -> None:
    _, models, _ = load_config_bundle("configs")
    variants = expand_input_variants(models["embed_bge_small_en_v15_quantized"])

    assert len(variants) == 3 * 4
    sample = variants[0]
    assert "sequence_length" in sample.input_profile
    assert "batch_size" in sample.input_profile


def test_expand_input_variants_for_gliner2_model() -> None:
    _, models, _ = load_config_bundle("configs")
    variants = expand_input_variants(models["ie_gliner2_multi_v1_onnx_experimental"])

    assert len(variants) == 3 * 3 * 3
    sample = variants[0]
    assert "document_token_length" in sample.input_profile
    assert "schema_label_count" in sample.input_profile
    assert "batch_size" in sample.input_profile


def test_resolve_vision_shape_uses_three_channels_for_dynamic_nchw() -> None:
    shape = _resolve_vision_shape(
        ["batch_size", "num_channels", "height", "width"],
        batch_size=4,
        image_size=[224, 224],
    )

    assert shape == [4, 3, 224, 224]
