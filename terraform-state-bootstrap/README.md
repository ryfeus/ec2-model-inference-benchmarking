# Terraform State Bootstrap

This directory creates the shared S3 bucket used for remote Terraform state.

Defaults:

- Region: `us-west-2`
- Versioning: enabled
- Encryption: `AES256`
- Public access: blocked
- Locking: consumers use S3 native lockfiles via `use_lockfile = true`

Run:

```bash
export AWS_PROFILE=default
export AWS_SDK_LOAD_CONFIG=1
eval "$(aws configure export-credentials --profile default --format env)"

terraform init
terraform validate
terraform plan -var='state_bucket_name=your-terraform-state-bucket'
terraform apply -var='state_bucket_name=your-terraform-state-bucket'
```

Verify:

```bash
aws s3api get-bucket-versioning --bucket your-terraform-state-bucket
aws s3api get-public-access-block --bucket your-terraform-state-bucket
aws s3api get-bucket-encryption --bucket your-terraform-state-bucket
```

The main project backend uses:

```text
s3://your-terraform-state-bucket/ec2-inference-benchmarking/dev/terraform.tfstate
```
