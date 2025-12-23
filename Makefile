.PHONY: help build up down logs clean test lint dev gpu-ollama-setup gpu-ollama-start gpu-ollama-stop gpu-ollama-status gpu-ollama-logs

# Default target
help:
	@echo "AI Search Makefile Commands:"
	@echo ""
	@echo "  make build    - Build all Docker images"
	@echo "  make up       - Start all services"
	@echo "  make down     - Stop all services"
	@echo "  make logs     - View service logs"
	@echo "  make clean    - Remove all containers and volumes"
	@echo "  make test     - Run tests for all services"
	@echo "  make lint     - Run linters for all services"
	@echo "  make dev      - Start in development mode"
	@echo ""
	@echo "GPU Ollama Commands (for K8s deployments):"
	@echo "  make gpu-ollama-setup  - Setup GPU Ollama container (first time)"
	@echo "  make gpu-ollama-start  - Start GPU Ollama container"
	@echo "  make gpu-ollama-stop   - Stop GPU Ollama container"
	@echo "  make gpu-ollama-status - Show GPU Ollama status"
	@echo "  make gpu-ollama-logs   - View GPU Ollama logs"
	@echo ""

# Build all Docker images
build:
	docker-compose build

# Start all services
up:
	docker-compose up -d

# Stop all services
down:
	docker-compose down

# View logs
logs:
	docker-compose logs -f

# View logs for specific service
logs-%:
	docker-compose logs -f $*

# Clean up everything
clean:
	docker-compose down -v --rmi local
	docker system prune -f

# Run tests
test:
	@echo "Running tests for all services..."
	cd services/api-gateway && python -m pytest tests/ -v
	cd services/github-sync-service && python -m pytest tests/ -v
	cd services/code-processor-service && python -m pytest tests/ -v
	cd services/embedding-service && python -m pytest tests/ -v
	cd services/search-service && python -m pytest tests/ -v
	cd services/chat-service && python -m pytest tests/ -v
	cd services/mcp-server && python -m pytest tests/ -v

# Run linters
lint:
	@echo "Running linters..."
	cd shared/python && ruff check . && mypy .
	cd services/api-gateway && ruff check . && mypy .
	cd services/github-sync-service && ruff check . && mypy .
	cd services/code-processor-service && ruff check . && mypy .
	cd services/embedding-service && ruff check . && mypy .
	cd services/search-service && ruff check . && mypy .
	cd services/chat-service && ruff check . && mypy .
	cd services/mcp-server && ruff check . && mypy .

# Development mode with hot reload
dev:
	docker-compose -f docker-compose.yaml -f docker-compose.dev.yaml up

# Build specific service
build-%:
	docker-compose build $*

# Restart specific service
restart-%:
	docker-compose restart $*

# Shell into specific service
shell-%:
	docker-compose exec $* /bin/bash

# Initialize MongoDB indexes
init-db:
	@echo "Initializing MongoDB indexes..."
	docker-compose exec api-gateway python -c "from app.init_db import init_indexes; import asyncio; asyncio.run(init_indexes())"

# Discover GitHub repositories
discover-repos:
	@echo "Discovering Epic Games repositories..."
	curl -X POST http://localhost:8001/discover -H "Content-Type: application/json" -d '{"force_refresh": false}'

# Health check all services
health:
	@echo "Checking service health..."
	@curl -s http://localhost:8000/health | jq . || echo "API Gateway: DOWN"
	@curl -s http://localhost:8001/health | jq . || echo "GitHub Sync: DOWN"
	@curl -s http://localhost:8002/health | jq . || echo "Code Processor: DOWN"
	@curl -s http://localhost:8003/health | jq . || echo "Embedding Service: DOWN"
	@curl -s http://localhost:8004/health | jq . || echo "Search Service: DOWN"
	@curl -s http://localhost:8005/health | jq . || echo "Chat Service: DOWN"
	@curl -s http://localhost:8006/health | jq . || echo "MCP Server: DOWN"

# ==========================================
# GPU Ollama Commands
# ==========================================
# GPU Ollama runs outside Kubernetes because Docker Desktop K8s
# doesn't support NVIDIA GPU passthrough via device plugin.
# K8s services connect via host.docker.internal:11435

OLLAMA_GPU_CONTAINER = ollama-gpu
OLLAMA_GPU_PORT = 11435
OLLAMA_GPU_VOLUME = ollama-gpu-data
OLLAMA_MODEL = qwen2.5-coder:7b

# Setup GPU Ollama (first time)
gpu-ollama-setup: gpu-ollama-start gpu-ollama-pull
	@echo "GPU Ollama setup complete!"
	@echo "Services should connect to: http://host.docker.internal:$(OLLAMA_GPU_PORT)"

# Start GPU Ollama container
gpu-ollama-start:
	@if docker ps -q -f name=$(OLLAMA_GPU_CONTAINER) | grep -q .; then \
		echo "GPU Ollama is already running"; \
	elif docker ps -aq -f name=$(OLLAMA_GPU_CONTAINER) | grep -q .; then \
		echo "Starting existing GPU Ollama container..."; \
		docker start $(OLLAMA_GPU_CONTAINER); \
	else \
		echo "Creating new GPU Ollama container..."; \
		docker run -d --gpus all \
			--name $(OLLAMA_GPU_CONTAINER) \
			-p $(OLLAMA_GPU_PORT):11434 \
			-v $(OLLAMA_GPU_VOLUME):/root/.ollama \
			--restart unless-stopped \
			ollama/ollama; \
	fi
	@echo "Waiting for Ollama to be ready..."
	@for i in 1 2 3 4 5 6 7 8 9 10; do \
		if curl -s http://localhost:$(OLLAMA_GPU_PORT)/api/tags > /dev/null 2>&1; then \
			echo "GPU Ollama is ready on port $(OLLAMA_GPU_PORT)"; \
			break; \
		fi; \
		sleep 2; \
	done

# Stop GPU Ollama container
gpu-ollama-stop:
	@if docker ps -q -f name=$(OLLAMA_GPU_CONTAINER) | grep -q .; then \
		echo "Stopping GPU Ollama..."; \
		docker stop $(OLLAMA_GPU_CONTAINER); \
	else \
		echo "GPU Ollama is not running"; \
	fi

# Show GPU Ollama status
gpu-ollama-status:
	@echo "=== GPU Ollama Status ==="
	@if docker ps -q -f name=$(OLLAMA_GPU_CONTAINER) | grep -q .; then \
		echo "Status: Running"; \
		echo "Port: $(OLLAMA_GPU_PORT)"; \
		echo ""; \
		echo "Loaded models:"; \
		curl -s http://localhost:$(OLLAMA_GPU_PORT)/api/tags | jq -r '.models[]? | "  - \(.name) (\(.size / 1073741824 | floor)GB)"' 2>/dev/null || echo "  (none)"; \
	elif docker ps -aq -f name=$(OLLAMA_GPU_CONTAINER) | grep -q .; then \
		echo "Status: Stopped"; \
		echo "Run: make gpu-ollama-start"; \
	else \
		echo "Status: Not installed"; \
		echo "Run: make gpu-ollama-setup"; \
	fi

# View GPU Ollama logs
gpu-ollama-logs:
	docker logs -f $(OLLAMA_GPU_CONTAINER)

# Pull model into GPU Ollama
gpu-ollama-pull:
	@echo "Pulling model $(OLLAMA_MODEL)..."
	docker exec $(OLLAMA_GPU_CONTAINER) ollama pull $(OLLAMA_MODEL)

# Remove GPU Ollama container and volume
gpu-ollama-clean:
	@echo "Removing GPU Ollama container and volume..."
	-docker stop $(OLLAMA_GPU_CONTAINER) 2>/dev/null
	-docker rm $(OLLAMA_GPU_CONTAINER) 2>/dev/null
	-docker volume rm $(OLLAMA_GPU_VOLUME) 2>/dev/null
	@echo "GPU Ollama cleaned up"
