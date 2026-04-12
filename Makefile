.PHONY: all run check-gpu up-cpu up-gpu pull wait down logs

MODEL_NAME = qwen2.5-coder:7b-instruct-q4_K_M

all: run

run: check-gpu pull
	@echo "Deployment complete. API is available at http://localhost:8080/docs"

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
	@until curl -s http://127.0.0.1:11434/api/tags > /dev/null; do \
		echo "Polling API..."; \
		sleep 2; \
	done
	@echo "Ollama API is reachable."

pull: wait
	@echo "Pulling the model $(MODEL_NAME)..."
	docker exec -i localscript_ollama ollama pull $(MODEL_NAME)
	@echo "Model $(MODEL_NAME) is ready for inference."

down:
	@docker compose down

logs:
	@docker compose logs -f


test-api:
	@docker exec -it localscript_backend pytest tests/test_api.py -v

test-sandbox:
	@docker exec -it localscript_backend pytest tests/test_sandbox.py -v

benchmark:
	@docker exec -it localscript_backend python -m tests.benchmark

smoke:
	@docker exec -it localscript_backend python tests/run_smoke.py

test-fast:
	@docker exec -it localscript_backend pytest tests/ -m "not slow" -v

test-e2e:
	@docker exec -it localscript_backend pytest tests/ -m "slow" -v

test-all:
	@docker exec -it localscript_backend pytest tests/ -v