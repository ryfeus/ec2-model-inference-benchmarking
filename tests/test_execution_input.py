from benchmark.config import load_config_bundle
from benchmark.phase1a import expand_input_variants
from scripts.build_execution_input import _should_emit_matrix_item, build_execution_input


def fake_terraform_outputs() -> dict:
    return {
        "cpu_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/cpu-x86:1",
        "cpu_x86_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/cpu-x86:1",
        "cpu_arm64_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/cpu-arm64:1",
        "gpu_cuda_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/gpu:1",
        "gliner2_cpu_x86_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/gliner2-cpu-x86:1",
        "gliner2_cpu_arm64_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/gliner2-cpu-arm64:1",
        "gliner2_gpu_cuda_job_definition_arn": "arn:aws:batch:us-west-2:123456789012:job-definition/gliner2-gpu:1",
        "benchmark_targets": {
            "c8a_xlarge": {
                "instance_type": "c8a.xlarge",
                "arch": "x86_64",
                "accelerator": "cpu",
                "job_queue_arn": "arn:aws:batch:us-west-2:123456789012:job-queue/c8a",
                "job_vcpus": 4,
                "job_memory": 7000,
                "job_gpus": 0,
            },
            "c8g_xlarge": {
                "instance_type": "c8g.xlarge",
                "arch": "arm64",
                "accelerator": "cpu",
                "job_queue_arn": "arn:aws:batch:us-west-2:123456789012:job-queue/c8g",
                "job_vcpus": 4,
                "job_memory": 7000,
                "job_gpus": 0,
            },
            "g6_xlarge": {
                "instance_type": "g6.xlarge",
                "arch": "x86_64",
                "accelerator": "nvidia",
                "job_queue_arn": "arn:aws:batch:us-west-2:123456789012:job-queue/g6",
                "job_vcpus": 4,
                "job_memory": 14000,
                "job_gpus": 1,
            },
        },
    }


def fake_assets_manifest() -> dict:
    return {
        "models": {
            "vision_resnet50_v2_7": {
                "status": "supported",
                "model_s3_uri": "s3://bucket/models/vision_resnet50_v2_7/model.onnx",
                "input_variants": {
                    "img224x224-bs1": {
                        "inputs_s3_uri": "s3://bucket/inputs/vision_resnet50_v2_7/img224x224-bs1/",
                        "input_profile": {"image_size": [224, 224], "batch_size": 1},
                        "batch_size": 1,
                    },
                    "img224x224-bs8": {
                        "inputs_s3_uri": "s3://bucket/inputs/vision_resnet50_v2_7/img224x224-bs8/",
                        "input_profile": {"image_size": [224, 224], "batch_size": 8},
                        "batch_size": 8,
                    },
                    "img224x224-bs16": {
                        "inputs_s3_uri": "s3://bucket/inputs/vision_resnet50_v2_7/img224x224-bs16/",
                        "input_profile": {"image_size": [224, 224], "batch_size": 16},
                        "batch_size": 16,
                    },
                    "img224x224-bs32": {
                        "inputs_s3_uri": "s3://bucket/inputs/vision_resnet50_v2_7/img224x224-bs32/",
                        "input_profile": {"image_size": [224, 224], "batch_size": 32},
                        "batch_size": 32,
                    },
                },
            },
            "ie_gliner2_multi_v1_onnx_experimental": {
                "status": "supported",
                "model_s3_uri": "s3://bucket/models/ie_gliner2_multi_v1_onnx_experimental/",
                "input_variants": {
                    variant.slug: {
                        "inputs_s3_uri": f"s3://bucket/inputs/ie_gliner2_multi_v1_onnx_experimental/{variant.slug}/",
                        "input_profile": variant.input_profile,
                        "batch_size": variant.batch_size,
                    }
                    for variant in expand_input_variants(
                        load_config_bundle("configs")[1]["ie_gliner2_multi_v1_onnx_experimental"]
                    )
                },
            }
        }
    }


def test_legacy_build_execution_input_expands_matrix() -> None:
    payload = build_execution_input(
        terraform_outputs=fake_terraform_outputs(),
        model_s3_uri="s3://bucket/models/resnet50.onnx",
        inputs_s3_uri="s3://bucket/inputs/resnet50/",
        results_prefix_s3_uri="s3://bucket/results/run-001/",
        targets=["c8a_xlarge", "g6_xlarge"],
        batch_sizes=[1, 4],
        concurrency_values=[1, 2],
        warmup_iterations=20,
        benchmark_iterations=200,
    )

    assert len(payload["benchmarks"]) == 8


def test_legacy_arm_target_uses_arm_definition() -> None:
    payload = build_execution_input(
        terraform_outputs=fake_terraform_outputs(),
        model_s3_uri="s3://bucket/models/resnet50.onnx",
        inputs_s3_uri="s3://bucket/inputs/resnet50/",
        results_prefix_s3_uri="s3://bucket/results/run-001/",
        targets=["c8g_xlarge"],
        batch_sizes=[1],
        concurrency_values=[1],
        warmup_iterations=20,
        benchmark_iterations=200,
    )

    benchmark = payload["benchmarks"][0]
    assert benchmark["jobDefinitionArn"].endswith("/cpu-arm64:1")
    assert benchmark["executionProvider"] == "cpu"


def test_matrix_build_execution_input_uses_family_specific_variants() -> None:
    config_targets, models, matrices = load_config_bundle("configs")
    payload = build_execution_input(
        terraform_outputs=fake_terraform_outputs(),
        config_targets=config_targets,
        models=models,
        matrix_model_ids=matrices["p1a_smoke"].model_ids[:1],
        assets_manifest=fake_assets_manifest(),
        results_prefix_s3_uri="s3://bucket/results/run-001/",
        selected_targets=["c8a_xlarge", "g6_xlarge"],
    )

    assert len(payload["benchmarks"]) == 2 * 4 * 3
    benchmark = payload["benchmarks"][0]
    assert benchmark["modelId"] == "vision_resnet50_v2_7"
    assert benchmark["runtime"] == "ort"
    assert benchmark["modelFamily"] == "vision"
    assert benchmark["executionProvider"] in {"CPUExecutionProvider", "CUDAExecutionProvider"}


def test_expand_input_variants_for_reranker() -> None:
    _, models, _ = load_config_bundle("configs")
    variants = expand_input_variants(models["rerank_ms_marco_minilm_l6_v2"])
    assert len(variants) == 2 * 2 * 3 * 3
    assert variants[0].input_profile["candidate_count"] in {10, 50, 100}


def test_cpu_matrix_filter_skips_risky_text_workloads() -> None:
    config_targets, models, _ = load_config_bundle("configs")
    text_variant = next(
        variant
        for variant in expand_input_variants(models["text_distilbert_sst2"])
        if variant.input_profile["sequence_length"] == 256 and variant.batch_size == 64
    )

    assert not _should_emit_matrix_item(
        config_targets["c8i_xlarge"],
        models["text_distilbert_sst2"],
        text_variant,
        concurrency=8,
    )
    assert _should_emit_matrix_item(
        config_targets["g6_xlarge"],
        models["text_distilbert_sst2"],
        text_variant,
        concurrency=8,
    )


def test_gliner2_matrix_uses_runtime_specific_job_definitions() -> None:
    config_targets, models, _ = load_config_bundle("configs")
    payload = build_execution_input(
        terraform_outputs=fake_terraform_outputs(),
        config_targets=config_targets,
        models=models,
        matrix_model_ids=["ie_gliner2_multi_v1_onnx_experimental"],
        assets_manifest=fake_assets_manifest(),
        results_prefix_s3_uri="s3://bucket/results/p1b/",
        selected_targets=["c8g_xlarge", "g6_xlarge"],
    )

    assert len(payload["benchmarks"]) == 2 * (3 * 3 * 3) * 3
    arm_item = next(item for item in payload["benchmarks"] if item["instanceType"] == "c8g.xlarge")
    gpu_item = next(item for item in payload["benchmarks"] if item["instanceType"] == "g6.xlarge")
    assert arm_item["runtime"] == "gliner2-onnx"
    assert arm_item["jobDefinitionArn"].endswith("/gliner2-cpu-arm64:1")
    assert gpu_item["jobDefinitionArn"].endswith("/gliner2-gpu:1")
