# AI Search

An AI-powered code search chatbot that enables semantic search and natural language queries across GitHub repositories using vector embeddings and large language models.

## Overview

AI Search indexes source code from GitHub repositories and provides intelligent code search capabilities through:

- **Semantic Search**: Find code by meaning, not just keywords
- **Natural Language Chat**: Ask questions about codebases in plain English
- **Code Context**: Get relevant code snippets with citations and explanations
- **Multi-Repository Support**: Search across multiple repositories simultaneously
- **MCP Integration**: Use as a tool with Claude Desktop or other MCP-compatible clients

## Features

### Intelligent Code Search
- Vector similarity search using Voyage AI's `voyage-code-3` embeddings
- Hybrid search combining semantic and keyword matching
- Result reranking for improved relevance
- Language and repository filtering

### Conversational Interface
- Natural language questions about code
- Context-aware responses with code citations
- Conversation history and follow-up questions
- Streaming responses for real-time interaction

### Repository Management
- Automatic GitHub repository discovery
- Incremental synchronization (only changed files)
- Support for 30+ programming languages
- Intelligent code chunking (functions, classes, modules)

### Developer Tools
- REST API with OpenAPI documentation
- MCP server for AI assistant integration
- WebSocket support for real-time streaming
- API key authentication for programmatic access

## Architecture

```
                                    +------------------+
                                    |     Web UI       |
                                    |   (React/Vite)   |
                                    +--------+---------+
                                             |
                                             v
+------------------+            +------------------------+
|   MCP Clients    |----------->|     API Gateway        |
| (Claude Desktop) |            |  (Auth, Rate Limit)    |
+------------------+            +--------+---------------+
                                         |
         +----------------+--------------+--------------+----------------+
         |                |              |              |                |
         v                v              v              v                v
+----------------+ +-------------+ +------------+ +-------------+ +------------+
|  GitHub Sync   | |    Code     | | Embedding  | |   Search    | |    Chat    |
|    Service     | |  Processor  | |  Service   | |   Service   | |  Service   |
+-------+--------+ +------+------+ +-----+------+ +------+------+ +-----+------+
        |                 |              |               |               |
        |                 |              |               |               |
        v                 v              v               v               v
+-------+--------+ +------+------+ +-----+------+ +------+------+ +-----+------+
|    GitHub      | |  Tree-sitter | | Voyage AI  | |   MongoDB   | | LLM API   |
|      API       | |   Parsing    | | Embeddings | | Vector Search| | (Claude)  |
+----------------+ +--------------+ +------------+ +--------------+ +-----------+
```

### Microservices

| Service | Port | Description |
|---------|------|-------------|
| **api-gateway** | 8000 | Authentication, routing, rate limiting |
| **github-sync-service** | 8001 | Repository discovery and file synchronization |
| **code-processor-service** | 8002 | Code parsing with Tree-sitter, semantic chunking |
| **embedding-service** | 8003 | Vector embeddings via Voyage AI |
| **search-service** | 8004 | Hybrid vector + keyword search |
| **chat-service** | 8005 | LLM-powered conversational interface |
| **mcp-server** | 8006 | Model Context Protocol server |
| **web-ui** | 3000 | React-based chat and search interface |

## Technology Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11+ / FastAPI |
| Frontend | React 18 / TypeScript / Vite / TailwindCSS |
| Database | MongoDB Atlas |
| Vector Search | MongoDB Atlas Vector Search |
| Embeddings | Voyage AI (voyage-code-3, 1024 dimensions) |
| Reranking | Voyage AI (rerank-2) |
| LLM | Anthropic Claude / OpenAI GPT-4 / Ollama |
| Message Queue | Redis Streams |
| Deployment | Kubernetes / Docker Compose |
| Code Parsing | Tree-sitter |

## Quick Start

### Prerequisites

- Docker Desktop 4.x+
- MongoDB Atlas account ([free tier available](https://www.mongodb.com/cloud/atlas))
- API Keys:
  - [GitHub Personal Access Token](https://github.com/settings/tokens) (repo read scope)
  - [Voyage AI API Key](https://www.voyageai.com/)
  - [Anthropic API Key](https://console.anthropic.com/) (or OpenAI)

### Local Development with Docker Compose

```bash
# Clone repository
git clone <repository-url>
cd ai-search

# Configure environment
cat > .env << 'EOF'
MONGODB_URI=mongodb+srv://user:pass@cluster.mongodb.net
GITHUB_TOKEN=github_pat_xxx
VOYAGE_API_KEY=pa-xxx
ANTHROPIC_API_KEY=sk-ant-xxx
JWT_SECRET_KEY=$(openssl rand -base64 32)
EOF

# Start all services
make build
make up

# Verify services are running
make health
```

### Access the Application

- **Web UI**: http://localhost:3000
- **API Documentation**: http://localhost:8000/docs
- **API Gateway**: http://localhost:8000

### First Steps

1. **Register a user account** via the Web UI or API
2. **Discover repositories** from GitHub
3. **Sync a repository** to index its code
4. **Search or chat** about the indexed code

## Deployment Options

| Environment | Description | Guide |
|-------------|-------------|-------|
| Docker Compose | Local development | [Quick Start](#quick-start) |
| Docker Desktop K8s | K8s testing locally | [Deployment Guide](docs/deployment/DEPLOYMENT.md#2-docker-desktop-kubernetes) |
| AWS EKS | Production on AWS | [Deployment Guide](docs/deployment/DEPLOYMENT.md#3-cloud-deployment---aws-eks) |
| Google GKE | Production on GCP | [Deployment Guide](docs/deployment/DEPLOYMENT.md#4-cloud-deployment---google-gke) |
| Azure AKS | Production on Azure | [Deployment Guide](docs/deployment/DEPLOYMENT.md#5-cloud-deployment---azure-aks) |

See [docs/deployment/](docs/deployment/) for detailed deployment guides.

## API Reference

### Authentication

```bash
# Register
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "securepass"}'

# Login
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "securepass"}'
```

### Repositories

```bash
# List repositories
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/repositories

# Discover repositories from GitHub org
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/repositories/discover

# Sync a repository
curl -X POST -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/repositories/{id}/sync
```

### Search

```bash
# Semantic search
curl -X POST http://localhost:8000/search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "authentication middleware",
    "limit": 10,
    "languages": ["python", "typescript"]
  }'
```

### Chat

```bash
# Create conversation
curl -X POST http://localhost:8000/chat/conversations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title": "Code Review"}'

# Send message
curl -X POST http://localhost:8000/chat/conversations/{id}/messages \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content": "How does the authentication system work?"}'
```

## MCP Server

AI Search includes a Model Context Protocol (MCP) server for integration with Claude Desktop and other MCP-compatible AI assistants.

### Available Tools

| Tool | Description |
|------|-------------|
| `search_code` | Search across indexed repositories |
| `get_file_content` | Retrieve specific file contents |
| `list_repositories` | List all indexed repositories |
| `get_function_signature` | Find function/method signatures |

### Claude Desktop Integration

Add to your Claude Desktop configuration (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "ai-search": {
      "command": "curl",
      "args": ["-N", "http://localhost:8006/mcp"]
    }
  }
}
```

## Configuration

### Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `MONGODB_URI` | MongoDB Atlas connection string | Yes |
| `GITHUB_TOKEN` | GitHub Personal Access Token | Yes |
| `GITHUB_ORG_NAME` | GitHub organization to index | No (default: `epicgames`) |
| `GITHUB_API_BASE_URL` | GitHub API URL (for Enterprise) | No (default: `https://api.github.com`) |
| `VOYAGE_API_KEY` | Voyage AI API key | Yes |
| `JWT_SECRET_KEY` | Secret for JWT signing | Yes |
| `LLM_PROVIDER` | LLM provider (`anthropic`, `openai`, `ollama`) | No (default: `ollama`) |
| `LLM_ANTHROPIC_API_KEY` | Anthropic API key | If using Anthropic |
| `LLM_OPENAI_API_KEY` | OpenAI API key | If using OpenAI |
| `OLLAMA_BASE_URL` | Ollama API URL | If using Ollama |

See [docs/deployment/CONFIGURATION.md](docs/deployment/CONFIGURATION.md) for complete configuration reference.

### GitHub Enterprise

To use with GitHub Enterprise instead of github.com:

```bash
GITHUB_API_BASE_URL=https://github.mycompany.com/api/v3
GITHUB_ORG_NAME=my-organization
GITHUB_TOKEN=ghp_xxx
```

### LLM Provider Options

**Anthropic Claude** (Recommended for best quality):
```bash
LLM_PROVIDER=anthropic
LLM_ANTHROPIC_API_KEY=sk-ant-xxx
```

**OpenAI GPT-4**:
```bash
LLM_PROVIDER=openai
LLM_OPENAI_API_KEY=sk-xxx
```

**Ollama** (Self-hosted, free):
```bash
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5-coder:7b
```

## Project Structure

```
ai-search/
├── services/
│   ├── api-gateway/          # REST API entry point
│   ├── github-sync-service/  # Repository synchronization
│   ├── code-processor-service/ # Code parsing and chunking
│   ├── embedding-service/    # Vector embeddings
│   ├── search-service/       # Semantic search
│   ├── chat-service/         # LLM chat interface
│   └── mcp-server/           # MCP protocol server
├── web-ui/                   # React frontend
├── shared/
│   └── python/
│       └── common/           # Shared models and utilities
├── k8s/
│   ├── base/                 # Base Kubernetes manifests
│   └── overlays/             # Environment-specific configs
├── docs/
│   └── deployment/           # Deployment documentation
├── docker-compose.yaml       # Local development setup
├── Makefile                  # Build and management commands
└── IMPLEMENTATION_PLAN.md    # Technical specification
```

## Development

### Prerequisites

- Python 3.11+
- Node.js 18+
- Docker Desktop
- MongoDB Atlas account

### Running Tests

```bash
make test
```

### Linting

```bash
make lint
```

### Building Images

```bash
# Build all services
make build

# Build specific service
make build-api-gateway
```

### Useful Commands

```bash
make help              # Show all commands
make up                # Start all services
make down              # Stop all services
make logs              # View all logs
make logs-chat-service # View specific service logs
make health            # Check all service health
make clean             # Remove containers and volumes
```

## Supported Languages

AI Search can parse and index code in the following languages:

| Language | Extension | Parser |
|----------|-----------|--------|
| Python | `.py` | Tree-sitter |
| JavaScript | `.js`, `.jsx` | Tree-sitter |
| TypeScript | `.ts`, `.tsx` | Tree-sitter |
| Java | `.java` | Tree-sitter |
| C/C++ | `.c`, `.cpp`, `.h`, `.hpp` | Tree-sitter |
| C# | `.cs` | Tree-sitter |
| Go | `.go` | Tree-sitter |
| Rust | `.rs` | Tree-sitter |
| Ruby | `.rb` | Tree-sitter |
| PHP | `.php` | Tree-sitter |
| Swift | `.swift` | Tree-sitter |
| Kotlin | `.kt` | Tree-sitter |
| Scala | `.scala` | Tree-sitter |
| SQL | `.sql` | Basic |
| Shell | `.sh`, `.bash` | Basic |
| YAML | `.yaml`, `.yml` | Basic |
| JSON | `.json` | Basic |
| Markdown | `.md` | Basic |
| HTML/CSS | `.html`, `.css` | Basic |

## Security

- JWT-based authentication with short-lived access tokens (15 min)
- API key support for programmatic access
- Rate limiting at the API gateway
- MongoDB Atlas TLS encryption
- Secrets management via External Secrets Operator (production)
- Automatic filtering of sensitive files (.env, credentials, etc.)

## Monitoring

All services expose:
- `/health` - Liveness probe
- `/health/ready` - Readiness probe
- `/metrics` - Prometheus metrics

Recommended monitoring stack:
- **Metrics**: Prometheus + Grafana
- **Logging**: Structured JSON logs + Loki
- **Tracing**: OpenTelemetry + Jaeger

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [Voyage AI](https://www.voyageai.com/) for code embeddings
- [MongoDB Atlas](https://www.mongodb.com/atlas) for vector search
- [Anthropic](https://www.anthropic.com/) for Claude LLM
- [Tree-sitter](https://tree-sitter.github.io/) for code parsing
- [FastAPI](https://fastapi.tiangolo.com/) for the Python backend
