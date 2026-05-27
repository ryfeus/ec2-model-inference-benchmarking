from math import isclose

from benchmark.metrics import estimated_cost_per_1m_inferences, flatten_result, percentile, summarize_latencies_ms


def test_percentile_calculation() -> None:
    values = [1.0, 2.0, 3.0, 4.0]
    assert isclose(percentile(values, 50), 2.5)
    summary = summarize_latencies_ms(values)
    assert isclose(summary["p95"], 3.85)


def test_cost_per_1m_formula() -> None:
    value = estimated_cost_per_1m_inferences(0.18, 100.0)
    assert isclose(value, 0.5)


def test_flatten_result_handles_failed_job() -> None:
    row = flatten_result(
        {
            "status": "failed",
            "error": "CUDAExecutionProvider requested but not available",
            "model_s3_uri": "s3://bucket/models/model.onnx",
            "instance_type": "g6.xlarge",
            "execution_provider_requested": "cuda",
            "gpu": {"available": False, "name": None, "utilization_percent_avg": None, "memory_used_mb_max": None},
        },
        instance_prices={"g6.xlarge": 0.804},
    )

    assert row["status"] == "failed"
    assert row["model_name"] == "model"
    assert row["latency_p95_ms"] is None
    assert row["estimated_cost_per_1m_inferences"] is None
