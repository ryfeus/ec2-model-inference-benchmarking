# Execution Input Artifacts

This directory is intentionally kept free of generated benchmark payloads in the public repo.

Files produced here usually contain:

- Batch job queue ARNs
- Batch job definition ARNs
- S3 model/input/output URIs
- run identifiers and result prefixes

Generate fresh execution payloads locally for your own AWS environment with:

```bash
python3 scripts/build_execution_input.py --help
```

For the matrix-based flow, stage assets first and then generate execution input from the resulting manifest.
