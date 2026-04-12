.PHONY: all run _run_internal check-gpu up-cpu up-gpu pull wait down logs env test-all test-fast test-e2e

ifneq (,$(wildcard ./.env))
    include .env
    export
endif

all: run

env:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env from .env.example"; \
	fi

run: env
	@$(MAKE) _run_internal

_run_internal: check-gpu wait pull
	@echo "Deployment complete. API is available at http://localhost:$(API_PORT)/docs"

check-gpu:
	@if nvidia-smi > /dev/null 2>&1; then \
		echo "NVIDIA GPU and drivers detected. Starting in GPU mode..."; \
		$(MAKE) up-gpu; \
	else \
		echo "No working NVIDIA GPU detected. Starting in CPU mode..."; \
		$(MAKE) up-cpu; \
	fi

up-cpu:
	docker compose -f docker-compose.yml up --build -d

up-gpu:
	docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d

wait:
	@echo "Waiting for Ollama API to become responsive..."
	@until curl -s http://localhost:$(OLLAMA_HOST_PORT)/api/tags > /dev/null; do \
		echo "Polling API..."; \
		sleep 2; \
	done
	@echo "Ollama API is reachable."

pull:
	@echo "Pulling the model $(MODEL_NAME)..."
	docker exec -i localscript_ollama ollama pull $(MODEL_NAME)
	@echo "Model $(MODEL_NAME) is ready for inference."

down:
	@docker compose down

ps: 
	@docker ps -a

logs:
	@docker compose logs -f

test-all:
	@docker exec -it localscript_backend pytest tests/ -v

test-fast:
	@docker exec -it localscript_backend pytest tests/ -m "not slow" -v

test-e2e:
	@docker exec -it localscript_backend pytest tests/ -m "slow" -v

benchmark:
	@docker exec -it localscript_backend python -m tests.benchmark

smoke:
	@docker exec -it localscript_backend python tests/run_smoke.py
