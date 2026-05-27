from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterator
from urllib.parse import urlparse


def _boto3():
    import boto3

    return boto3


def parse_s3_uri(uri: str) -> tuple[str, str]:
    parsed = urlparse(uri)
    if parsed.scheme != "s3" or not parsed.netloc:
        raise ValueError(f"Expected S3 URI, got: {uri}")
    return parsed.netloc, parsed.path.lstrip("/")


def ensure_trailing_slash(uri: str) -> str:
    return uri if uri.endswith("/") else f"{uri}/"


def download_file(s3_uri: str, destination_dir: Path) -> Path:
    bucket, key = parse_s3_uri(s3_uri)
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination_path = destination_dir / Path(key).name
    _boto3().client("s3").download_file(bucket, key, str(destination_path))
    return destination_path


def download_prefix(s3_uri_prefix: str, destination_dir: Path) -> Path:
    bucket, prefix = parse_s3_uri(ensure_trailing_slash(s3_uri_prefix))
    destination_dir.mkdir(parents=True, exist_ok=True)
    client = _boto3().client("s3")
    paginator = client.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if key.endswith("/"):
                continue
            relative_path = key.removeprefix(prefix)
            if not relative_path:
                continue
            destination_path = destination_dir / relative_path
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(bucket, key, str(destination_path))

    return destination_dir


def upload_json(s3_uri: str, payload: dict[str, Any]) -> None:
    bucket, key = parse_s3_uri(s3_uri)
    body = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
    _boto3().client("s3").put_object(
        Bucket=bucket,
        Key=key,
        Body=body,
        ContentType="application/json",
    )


def upload_file(path: str | Path, s3_uri: str, content_type: str | None = None) -> None:
    bucket, key = parse_s3_uri(s3_uri)
    kwargs: dict[str, Any] = {}
    if content_type:
        kwargs["ExtraArgs"] = {"ContentType": content_type}
    _boto3().client("s3").upload_file(str(path), bucket, key, **kwargs)


def upload_directory(directory: str | Path, s3_uri_prefix: str) -> None:
    bucket, prefix = parse_s3_uri(ensure_trailing_slash(s3_uri_prefix))
    client = _boto3().client("s3")
    root = Path(directory)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        key = f"{prefix}{path.relative_to(root).as_posix()}"
        client.upload_file(str(path), bucket, key)


def iter_json_objects(s3_uri_prefix: str) -> Iterator[tuple[str, dict[str, Any]]]:
    bucket, prefix = parse_s3_uri(ensure_trailing_slash(s3_uri_prefix))
    client = _boto3().client("s3")
    paginator = client.get_paginator("list_objects_v2")

    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if not key.endswith(".json"):
                continue
            response = client.get_object(Bucket=bucket, Key=key)
            payload = json.loads(response["Body"].read().decode("utf-8"))
            yield f"s3://{bucket}/{key}", payload


class ScratchDir(TemporaryDirectory):
    def __enter__(self) -> "ScratchDir":
        super().__enter__()
        return self

    @property
    def path(self) -> Path:
        return Path(self.name)
