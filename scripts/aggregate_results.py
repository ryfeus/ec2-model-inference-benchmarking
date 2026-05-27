from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

from benchmark.metrics import flatten_result
from benchmark.s3_io import iter_json_objects


def load_instance_prices(path: str | None) -> dict[str, float]:
    if not path:
        return {}
    with Path(path).open(newline="") as handle:
        reader = csv.DictReader(handle)
        return {row["instance_type"]: float(row["hourly_usd"]) for row in reader}


def aggregate_rows(results_prefix_s3_uri: str, instance_prices: dict[str, float]) -> list[dict[str, Any]]:
    rows = [flatten_result(payload, instance_prices=instance_prices) for _, payload in iter_json_objects(results_prefix_s3_uri)]
    rows.sort(
        key=lambda row: (
            row.get("model_name") or "",
            row.get("execution_provider_requested") or "",
            row.get("batch_size") if row.get("batch_size") is not None else float("inf"),
            row.get("concurrency") if row.get("concurrency") is not None else float("inf"),
            row.get("latency_p95_ms") if row.get("latency_p95_ms") is not None else float("inf"),
            -row.get("throughput_qps") if row.get("throughput_qps") is not None else float("inf"),
        )
    )
    return rows


def write_csv(rows: list[dict[str, Any]], output_path: str) -> None:
    fieldnames: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row.keys():
            if key not in seen:
                seen.add(key)
                fieldnames.append(key)
    with Path(output_path).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Aggregate benchmark result JSON files into CSV.")
    parser.add_argument("--results-prefix-s3-uri", required=True)
    parser.add_argument("--instance-prices-csv")
    parser.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    prices = load_instance_prices(args.instance_prices_csv)
    rows = aggregate_rows(args.results_prefix_s3_uri, prices)
    write_csv(rows, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
