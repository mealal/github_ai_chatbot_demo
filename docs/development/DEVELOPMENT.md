# AI Search Development Guide

Complete guide for setting up a development environment and contributing to AI Search.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Development Setup](#development-setup)
3. [Project Structure](#project-structure)
4. [Running Services](#running-services)
5. [Testing](#testing)
6. [Code Style](#code-style)
7. [Adding a New Service](#adding-a-new-service)
8. [Database Operations](#database-operations)
9. [Debugging](#debugging)
10. [Common Tasks](#common-tasks)

---

## Prerequisites

### Required Software

| Software | Version | Installation |
|----------|---------|--------------|
| Python | 3.11+ | [python.org](https://www.python.org/downloads/) |
| Node.js | 18+ | [nodejs.org](https://nodejs.org/) |
| Docker Desktop | 4.x+ | [docker.com](https://www.docker.com/products/docker-desktop/) |
| Git | 2.x+ | [git-scm.com](https://git-scm.com/) |

### Required Accounts

| Service | Purpose | Sign Up |
|---------|---------|---------|
| MongoDB Atlas | Database | [mongodb.com/cloud/atlas](https://www.mongodb.com/cloud/atlas) |
| GitHub | Repository access | [github.com](https://github.com/settings/tokens) |
| Voyage AI | Embeddings | [voyageai.com](https://www.voyageai.com/) |
| Anthropic (optional) | LLM | [console.anthropic.com](https://console.anthropic.com/) |

### System Requirements

- **RAM**: 16GB minimum (recommended for running all services)
- **Disk**: 10GB free space
- **OS**: Windows 10/11, macOS 12+, or Linux

---

## Development Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd ai-search
```

### 2. Create Environment File

```bash
# Copy example environment file
cp .env.example .env

# Edit with your credentials
# Required variables:
MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net
GITHUB_TOKEN=github_pat_xxx
VOYAGE_API_KEY=pa-xxx
JWT_SECRET_KEY=$(openssl rand -base64 32)

# Optional (for cloud LLM):
LLM_PROVIDER=anthropic
LLM_ANTHROPIC_API_KEY=sk-ant-xxx
```

### 3. Set Up Python Environment

```bash
# Create virtual environment
python -m venv venv

# Activate (Windows)
.\venv\Scripts\activate

# Activate (macOS/Linux)
source venv/bin/activate

# Install shared library
pip install -e shared/python

# Install development dependencies
pip install ruff mypy pytest pytest-asyncio pytest-cov httpx
```

### 4. Set Up Node.js Environment (Web UI)

```bash
cd web-ui
npm install
cd ..
```

### 5. Start Infrastructure Services

```bash
# Start Redis (required for all services)
docker run -d --name redis -p 6379:6379 redis:7-alpine

# Or use Docker Compose for everything
docker-compose up -d redis
```

### 6. Set Up MongoDB Atlas

1. Create a free cluster at [MongoDB Atlas](https://www.mongodb.com/cloud/atlas)
2. Create a database user
3. Whitelist your IP address (or use 0.0.0.0/0 for development)
4. Get the connection string and add to `.env`
5. Create required indexes (see [docs/atlas-indexes.md](../atlas-indexes.md))

---

## Project Structure

```
ai-search/
├── services/                    # Microservices
│   ├── api-gateway/             # REST API entry point
│   │   ├── app/
│   │   │   ├── main.py          # FastAPI application
│   │   │   ├── routers/         # API endpoints
│   │   │   ├── middleware/      # Request middleware
│   │   │   └── dependencies/    # Dependency injection
│   │   ├── tests/               # Service tests
│   │   ├── Dockerfile
│   │   └── pyproject.toml
│   │
│   ├── github-sync-service/     # Repository synchronization
│   ├── code-processor-service/  # Code parsing
│   ├── embedding-service/       # Vector embeddings
│   ├── search-service/          # Semantic search
│   ├── chat-service/            # LLM conversations
│   └── mcp-server/              # MCP protocol
│
├── web-ui/                      # React frontend
│   ├── src/
│   │   ├── components/          # React components
│   │   ├── pages/               # Page components
│   │   ├── hooks/               # Custom hooks
│   │   ├── services/            # API clients
│   │   └── types/               # TypeScript types
│   ├── package.json
│   └── vite.config.ts
│
├── shared/                      # Shared code
│   └── python/
│       └── common/
│           ├── models/          # Pydantic models
│           ├── utils/           # Utilities
│           └── config.py        # Configuration
│
├── k8s/                         # Kubernetes manifests
│   ├── base/                    # Base configuration
│   └── overlays/                # Environment overrides
│
├── docs/                        # Documentation
│   ├── api/                     # API reference
│   ├── architecture/            # Architecture docs
│   ├── deployment/              # Deployment guides
│   └── development/             # This guide
│
├── docker-compose.yaml          # Local development
├── Makefile                     # Build commands
└── .env.example                 # Environment template
```

---

## Running Services

### Option 1: Docker Compose (Recommended)

Run all services together:

```bash
# Build and start all services
make build
make up

# View logs
make logs

# Stop all services
make down
```

### Option 2: Individual Services (Development)

Run services individually for faster iteration:

```bash
# Terminal 1: Start Redis
docker run -d --name redis -p 6379:6379 redis:7-alpine

# Terminal 2: API Gateway
cd services/api-gateway
pip install -e .
uvicorn app.main:app --reload --port 8000

# Terminal 3: Search Service
cd services/search-service
pip install -e .
uvicorn app.main:app --reload --port 8004

# Terminal 4: Chat Service
cd services/chat-service
pip install -e .
uvicorn app.main:app --reload --port 8005

# Terminal 5: Web UI
cd web-ui
npm run dev
```

### Option 3: Mixed Mode

Run infrastructure in Docker, services locally:

```bash
# Start infrastructure
docker-compose up -d redis

# Run specific service locally with hot reload
cd services/api-gateway
uvicorn app.main:app --reload --port 8000
```

### Service URLs (Local Development)

| Service | URL |
|---------|-----|
| Web UI | http://localhost:3000 |
| API Gateway | http://localhost:8000 |
| API Docs | http://localhost:8000/docs |
| GitHub Sync | http://localhost:8001 |
| Code Processor | http://localhost:8002 |
| Embedding Service | http://localhost:8003 |
| Search Service | http://localhost:8004 |
| Chat Service | http://localhost:8005 |
| MCP Server | http://localhost:8006 |

---

## Testing

### Running Tests

```bash
# Run all tests
make test

# Run tests for specific service
cd services/api-gateway
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=app --cov-report=html

# Run specific test file
pytest tests/test_auth.py -v

# Run specific test
pytest tests/test_auth.py::test_login -v
```

### Test Structure

Each service has a `tests/` directory:

```
services/api-gateway/tests/
├── __init__.py
├── conftest.py          # Pytest fixtures
├── test_auth.py         # Authentication tests
├── test_repositories.py # Repository tests
├── test_search.py       # Search tests
└── test_chat.py         # Chat tests
```

### Writing Tests

```python
# tests/test_example.py
import pytest
from httpx import AsyncClient
from app.main import app

@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac

@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

@pytest.mark.asyncio
async def test_search_requires_auth(client):
    response = await client.post("/api/v1/search", json={"query": "test"})
    assert response.status_code == 401
```

### Test Fixtures

Common fixtures in `conftest.py`:

```python
import pytest
from motor.motor_asyncio import AsyncIOMotorClient

@pytest.fixture(scope="session")
def event_loop():
    import asyncio
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
async def test_db():
    client = AsyncIOMotorClient("mongodb://localhost:27017")
    db = client["test_db"]
    yield db
    await client.drop_database("test_db")
    client.close()

@pytest.fixture
async def auth_headers(client):
    # Register and login a test user
    await client.post("/api/v1/auth/register", json={
        "email": "test@test.com",
        "name": "Test User",
        "password": "testpass123"
    })
    response = await client.post("/api/v1/auth/login", json={
        "email": "test@test.com",
        "password": "testpass123"
    })
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
```

---

## Code Style

### Python

We use [Ruff](https://github.com/astral-sh/ruff) for linting and formatting.

```bash
# Check code
ruff check .

# Fix auto-fixable issues
ruff check --fix .

# Format code
ruff format .
```

Configuration in `pyproject.toml`:

```toml
[tool.ruff]
target-version = "py311"
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP"]
ignore = ["E501"]  # Line length handled by formatter

[tool.ruff.lint.isort]
known-first-party = ["common", "app"]
```

### Type Checking

```bash
# Run mypy
mypy .

# Check specific directory
mypy services/api-gateway/app
```

Configuration in `pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.11"
strict = true
ignore_missing_imports = true
```

### TypeScript (Web UI)

```bash
cd web-ui

# Lint
npm run lint

# Type check
npm run type-check

# Format
npm run format
```

### Pre-commit Hooks

Set up pre-commit hooks:

```bash
pip install pre-commit
pre-commit install
```

`.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.1.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.7.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic, fastapi]
```

---

## Adding a New Service

### 1. Create Service Directory

```bash
mkdir -p services/my-service/app
mkdir -p services/my-service/tests
```

### 2. Create pyproject.toml

```toml
[project]
name = "my-service"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.104.0",
    "uvicorn>=0.24.0",
    "common @ file:///${PROJECT_ROOT}/../../shared/python",
]

[project.optional-dependencies]
dev = ["pytest", "pytest-asyncio", "httpx", "ruff", "mypy"]

[tool.ruff]
target-version = "py311"
line-length = 100
```

### 3. Create Main Application

```python
# services/my-service/app/main.py
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger

settings = get_settings()
logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_logging(service_name="my-service")
    logger.info("Starting my-service")
    yield
    logger.info("Shutting down my-service")

app = FastAPI(
    title="My Service",
    version="0.1.0",
    lifespan=lifespan,
)

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "my-service"}
```

### 4. Create Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Copy shared library
COPY shared/python /shared/python
RUN pip install -e /shared/python

# Copy service
COPY services/my-service/pyproject.toml .
COPY services/my-service/app ./app

RUN pip install -e .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8007"]
```

### 5. Add to Docker Compose

```yaml
# docker-compose.yaml
my-service:
  build:
    context: .
    dockerfile: services/my-service/Dockerfile
  ports:
    - "8007:8007"
  environment:
    - SERVICE_NAME=my-service
    - SERVICE_PORT=8007
  depends_on:
    - redis
  networks:
    - ai-search-network
```

### 6. Add Kubernetes Manifests

Create `k8s/base/services/my-service.yaml` following the pattern of existing services.

---

## Database Operations

### MongoDB Shell

```bash
# Connect via mongosh
mongosh "mongodb+srv://cluster.mongodb.net/ai_search" --username admin

# List collections
show collections

# Query repositories
db.repositories.find().limit(5)

# Count code chunks
db.code_chunks.countDocuments()

# Find chunks by language
db.code_chunks.find({language: "python"}).limit(10)
```

### Common Queries

```javascript
// Find repository by name
db.repositories.findOne({full_name: "EpicGames/UnrealEngine"})

// Get sync status
db.repositories.find({sync_status: "syncing"})

// Count chunks per repository
db.code_chunks.aggregate([
  {$group: {_id: "$repository_id", count: {$sum: 1}}},
  {$sort: {count: -1}}
])

// Find chunks without embeddings
db.code_chunks.countDocuments({embedding: null})

// Clean up stale sync jobs
db.sync_jobs.updateMany(
  {status: "pending", created_at: {$lt: new Date(Date.now() - 30*60*1000)}},
  {$set: {status: "failed", error_message: "Timed out"}}
)
```

### Creating Indexes

See [docs/atlas-indexes.md](../atlas-indexes.md) for required index definitions.

---

## Debugging

### Service Logs

```bash
# All services (Docker Compose)
make logs

# Specific service
make logs-api-gateway
docker-compose logs -f api-gateway

# Kubernetes
kubectl logs -f deployment/api-gateway -n ai-search
```

### Debug Mode

Enable debug mode for verbose logging:

```bash
# Environment variable
SERVICE_DEBUG=true
SERVICE_LOG_LEVEL=DEBUG

# Or in docker-compose.yaml
environment:
  - SERVICE_DEBUG=true
```

### VS Code Debugging

`.vscode/launch.json`:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "API Gateway",
      "type": "python",
      "request": "launch",
      "module": "uvicorn",
      "args": ["app.main:app", "--reload", "--port", "8000"],
      "cwd": "${workspaceFolder}/services/api-gateway",
      "envFile": "${workspaceFolder}/.env"
    }
  ]
}
```

### Network Debugging

```bash
# Test service connectivity
docker-compose exec api-gateway curl http://search-service:8004/health

# Check DNS resolution
docker-compose exec api-gateway nslookup search-service

# Kubernetes
kubectl run debug --rm -it --image=curlimages/curl -- sh
curl http://api-gateway.ai-search:8000/health
```

---

## Common Tasks

### Rebuild a Single Service

```bash
# Docker Compose
docker-compose build api-gateway
docker-compose up -d api-gateway

# Kubernetes
docker build -t ai-search/api-gateway:latest -f services/api-gateway/Dockerfile .
kubectl rollout restart deployment/api-gateway -n ai-search
```

### Reset Database

```bash
# Drop and recreate collections
mongosh "mongodb+srv://..." --eval "
  use ai_search;
  db.code_chunks.drop();
  db.files.drop();
  db.repositories.updateMany({}, {\$set: {sync_status: 'not_synced', file_count: 0}});
"
```

### Re-sync a Repository

```bash
# Via API
curl -X POST http://localhost:8000/api/v1/repositories/{id}/sync \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"sync_type": "full"}'
```

### Generate Embeddings for Existing Chunks

```bash
# Via embedding service API
curl -X POST http://localhost:8003/batch/reembed \
  -H "Content-Type: application/json" \
  -d '{"repository_id": "xxx", "batch_size": 100}'
```

### Update Shared Library

After modifying `shared/python/common`:

```bash
# Reinstall in each service
pip install -e shared/python

# Or rebuild all Docker images
make build
```

### View API Documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json
