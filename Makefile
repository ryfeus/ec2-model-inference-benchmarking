terraform-init:
	cd terraform && terraform init

terraform-plan:
	cd terraform && terraform plan

terraform-apply:
	cd terraform && terraform apply

terraform-output:
	cd terraform && terraform output -json > ../terraform-output.json

ecr-login:
	./scripts/ecr_login.sh

docker-build-cpu:
	docker buildx build --platform linux/amd64 -f docker/Dockerfile.cpu -t "$$ECR_REPOSITORY_URL:cpu-x86" --push .
	docker buildx build --platform linux/arm64 -f docker/Dockerfile.cpu -t "$$ECR_REPOSITORY_URL:cpu-arm64" --push .

docker-build-gpu:
	docker buildx build --platform linux/amd64 -f docker/Dockerfile.gpu-cuda -t "$$ECR_REPOSITORY_URL:gpu-cuda" --push .

docker-build-gliner2:
	docker buildx build --platform linux/amd64 -f docker/Dockerfile.gliner2-onnx -t "$$ECR_REPOSITORY_URL:gliner2-onnx-cpu-x86" --push .
	docker buildx build --platform linux/arm64 -f docker/Dockerfile.gliner2-onnx -t "$$ECR_REPOSITORY_URL:gliner2-onnx-cpu-arm64" --push .
	docker buildx build --platform linux/amd64 -f docker/Dockerfile.gliner2-onnx-gpu -t "$$ECR_REPOSITORY_URL:gliner2-onnx-gpu-cuda" --push .

remote-build-gliner2-gpu:
	CODEBUILD_PROJECT=$${CODEBUILD_PROJECT} \
	SOURCE_BUCKET=$${SOURCE_BUCKET} \
	AWS_REGION=$${AWS_REGION:-us-west-2} \
	SOURCE_PREFIX=$${SOURCE_PREFIX:-codebuild-source} \
	IMAGE_REPO_NAME=$${IMAGE_REPO_NAME} \
	BASE_IMAGE=$${BASE_IMAGE} \
	IMAGE_TAG=gliner2-onnx-gpu-cuda \
	DOCKERFILE=docker/Dockerfile.gliner2-onnx-gpu \
	BUILD_CONTEXT=. \
	./scripts/start_remote_codebuild_s3.sh

test:
	python3 -m pytest tests
