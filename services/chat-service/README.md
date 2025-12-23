# Chat Service

AI-powered chat service for answering code questions using LLMs with RAG (Retrieval Augmented Generation).

## Overview

The Chat Service provides:

- **Multi-Provider LLM Support**: Anthropic Claude, OpenAI GPT-4, Ollama
- **RAG Pipeline**: Retrieves relevant code context for answers
- **Streaming Responses**: Real-time token streaming via SSE
- **Citation Tracking**: Links answers to source code
- **Conversation Management**: Maintains chat history

## Port

- **Default**: 8005

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/generate` | POST | Generate chat response |
| `/generate/stream` | POST | Stream chat response |
| `/models` | GET | Get model information |

## Project Structure

```
chat-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   └── services/
│       ├── __init__.py
│       ├── llm_client.py     # LLM provider abstraction
│       ├── context_builder.py # RAG context preparation
│       └── conversation_manager.py # Response generation
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## LLM Providers

### Anthropic Claude (Default)

```bash
LLM_PROVIDER=anthropic
LLM_ANTHROPIC_API_KEY=sk-ant-xxx
LLM_ANTHROPIC_MODEL=claude-sonnet-4-20250514
```

### OpenAI GPT-4

```bash
LLM_PROVIDER=openai
LLM_OPENAI_API_KEY=sk-xxx
LLM_OPENAI_MODEL=gpt-4o
```

### Ollama (Self-Hosted)

```bash
LLM_PROVIDER=ollama
LLM_OLLAMA_BASE_URL=http://ollama:11434
LLM_OLLAMA_MODEL=qwen2.5-coder:7b
```

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | LLM provider | `anthropic` |
| `LLM_ANTHROPIC_API_KEY` | Anthropic API key | - |
| `LLM_ANTHROPIC_MODEL` | Claude model | `claude-sonnet-4-20250514` |
| `LLM_OPENAI_API_KEY` | OpenAI API key | - |
| `LLM_OPENAI_MODEL` | GPT model | `gpt-4o` |
| `LLM_OLLAMA_BASE_URL` | Ollama URL | `http://ollama:11434` |
| `LLM_OLLAMA_MODEL` | Ollama model | `qwen2.5-coder:7b` |
| `LLM_MAX_TOKENS` | Max response tokens | `4096` |
| `LLM_TEMPERATURE` | Response temperature | `0.7` |
| `SERVICE_SEARCH_URL` | Search service URL | `http://search-service:8004` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## RAG Pipeline

1. **Query Analysis**: Extract intent from user message
2. **Context Retrieval**: Search for relevant code chunks
3. **Context Building**: Format code with metadata
4. **Prompt Construction**: Build system + user prompt
5. **LLM Generation**: Generate response with citations
6. **Citation Extraction**: Map references to source

### Context Template

```
You are a code assistant with access to the following codebase:

[Repository: UnrealEngine]
File: src/auth/middleware.py (lines 45-78)
```python
def authenticate_request(request):
    """Authenticate incoming request."""
    token = request.headers.get("Authorization")
    ...
```

Answer the user's question using the code context above.
Cite specific files when referencing code.
```

## Running Locally

```bash
# Install dependencies
cd services/chat-service
pip install -e ".[dev]"

# Set API key
export LLM_ANTHROPIC_API_KEY=sk-ant-xxx

# Run with uvicorn
uvicorn app.main:app --reload --port 8005
```

## Docker

```bash
# Build
docker build -t ai-search/chat-service:latest .

# Run with Anthropic
docker run -p 8005:8005 \
  -e LLM_PROVIDER=anthropic \
  -e LLM_ANTHROPIC_API_KEY=sk-ant-xxx \
  ai-search/chat-service:latest
```

## API Examples

### Generate Response

```bash
curl -X POST http://localhost:8005/generate \
  -H "Content-Type: application/json" \
  -d '{
    "conversation_id": "...",
    "messages": [
      {"role": "user", "content": "How does authentication work?"}
    ],
    "context": {
      "max_results": 5,
      "repositories": ["UnrealEngine"],
      "languages": ["python"]
    }
  }'
```

Response:
```json
{
  "content": "Authentication in this codebase uses JWT tokens. The main entry point is...",
  "citations": [
    {
      "chunk_id": "...",
      "file_path": "src/middleware/auth.py",
      "repository": "UnrealEngine",
      "start_line": 45,
      "end_line": 78,
      "relevance_score": 0.95,
      "snippet": "def authenticate_request(request)..."
    }
  ],
  "tokens_used": 1250
}
```

### Streaming Response

```bash
curl -N -X POST http://localhost:8005/generate/stream \
  -H "Content-Type: application/json" \
  -d '{
    "conversation_id": "...",
    "messages": [{"role": "user", "content": "Explain the login flow"}],
    "stream": true
  }'
```

Response (SSE):
```
event: token
data: Authentication

event: token
data:  in

event: token
data:  this

event: citations
data: [{"chunk_id": "...", "file_path": "auth.py", ...}]

event: done
data: {"tokens_used": 1250}
```

### Get Models

```bash
curl http://localhost:8005/models
```

Response:
```json
{
  "provider": "anthropic",
  "model": "claude-sonnet-4-20250514",
  "max_tokens": 4096
}
```

## Context Settings

| Setting | Description | Default |
|---------|-------------|---------|
| `max_results` | Max code chunks in context | `5` |
| `repositories` | Filter by repositories | All |
| `languages` | Filter by languages | All |

## Streaming Events

| Event | Description |
|-------|-------------|
| `token` | Single generated token |
| `citations` | Code citations |
| `error` | Error occurred |
| `done` | Generation complete |

## Testing

```bash
# Run tests
pytest tests/ -v

# With mocked LLM
pytest tests/ --mock-llm
```

## Using with Ollama

For local/GPU inference:

```bash
# Start Ollama (outside Docker for GPU access)
docker run -d --gpus all -v ollama:/root/.ollama -p 11435:11434 ollama/ollama

# Pull a model
docker exec ollama ollama pull qwen2.5-coder:7b

# Configure chat service
LLM_PROVIDER=ollama
LLM_OLLAMA_BASE_URL=http://host.docker.internal:11435
LLM_OLLAMA_MODEL=qwen2.5-coder:7b
```

## Troubleshooting

### Generic Error Response

Check chat service logs for actual error:
```bash
docker-compose logs chat-service
```

### Slow Responses

1. Reduce `max_results` for less context
2. Use a smaller/faster model
3. Check LLM API latency

### Missing Citations

1. Verify search returns results
2. Check search service connectivity
3. Ensure repositories are synced
