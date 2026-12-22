IMAGE        ?= devils-advocate
TAG          ?= local
PORT         ?= 8000
MAX_MB       ?= 200
# "make run" starts only the backend and points it at an Ollama on the host machine.
LLM_BASE_URL ?= http://host.docker.internal:11434/v1
LLM_MODEL    ?= llama3.2:3b
# Off here so "make run" never downloads a model into your own Ollama. Pull it yourself
# (ollama pull $(LLM_MODEL)) or run with LLM_AUTO_PULL=true.
LLM_AUTO_PULL ?= false

# Task checks. On Windows without make: python scripts/check.py m2-t1
PYTHON ?= $(shell command -v python3 || command -v python)

.PHONY: help build run test clean image-size
.DEFAULT_GOAL := help

help: ## List targets
	@grep -E '^[a-z%-]+:.*##' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/'

build: ## Build the app image
	docker build --target runtime -t $(IMAGE):$(TAG) .

run: build ## Run the backend alone, without the web page: non-root, read-only root filesystem, data in a volume
	docker run --rm --name devils-advocate \
		-p $(PORT):8000 \
		--read-only --tmpfs /tmp \
		--cap-drop ALL --security-opt no-new-privileges \
		--add-host host.docker.internal:host-gateway \
		-v devils-advocate-data:/data \
		-e LLM_BASE_URL=$(LLM_BASE_URL) -e LLM_MODEL=$(LLM_MODEL) -e LLM_AUTO_PULL=$(LLM_AUTO_PULL) \
		$(IMAGE):$(TAG)

test: ## Lint and unit tests inside a container (no local Python needed)
	docker build --target test -t $(IMAGE):test .
	docker run --rm --read-only --tmpfs /tmp $(IMAGE):test

image-size: build ## Print the image size and fail if it is over MAX_MB
	@bytes=$$(docker image inspect $(IMAGE):$(TAG) --format '{{.Size}}'); \
	mb=$$((bytes / 1000000)); \
	echo "$(IMAGE):$(TAG) is $$mb MB (limit $(MAX_MB) MB)"; \
	test $$mb -lt $(MAX_MB)

check-%: ## Check your tasks: make check-m2-t1 (one), make check-m2 (one member), make check-all
	@$(PYTHON) scripts/check.py $*

clean: ## Remove the built images, the "make run" data volume and local caches
	-docker rm -f devils-advocate
	-docker rmi -f $(IMAGE):$(TAG) $(IMAGE):test
	-docker volume rm devils-advocate-data
	rm -rf .pytest_cache .ruff_cache
