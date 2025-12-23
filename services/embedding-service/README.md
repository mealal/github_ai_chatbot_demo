# Embedding Service

Generates vector embeddings for code chunks using Voyage AI, enabling semantic code search.

## Overview

The Embedding Service:

- **Generates Embeddings**: Uses Voyage AI's code-optimized models
- **Batch Processing**: Efficiently processes multiple chunks
- **Query Embedding**: Embeds search queries for vector search
- **Reranking**: Reranks search results for better relevance
- **Re-embedding**: Updates embeddings when models change

## Port

- **Default**: 8003

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/embed` | POST | Embed code chunks |
| `/embed/query` | POST | Embed search query |
| `/rerank` | POST | Rerank search results |
| `/reembed` | POST | Re-embed all chunks |
| `/models` | GET | Get model information |

## Project Structure

```
embedding-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   └── services/
│       ├── __init__.py
│       ├── voyage_client.py  # Voyage AI client
│       └── batch_processor.py # Batch embedding logic
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Voyage AI Models

| Model | Purpose | Dimensions |
|-------|---------|------------|
| `voyage-code-3` | Code embeddings | 1024 |
| `rerank-2` | Result reranking | N/A |

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `VOYAGE_API_KEY` | Voyage AI API key | Required |
| `VOYAGE_EMBEDDING_MODEL` | Embedding model | `voyage-code-3` |
| `VOYAGE_RERANK_MODEL` | Rerank model | `rerank-2` |
| `VOYAGE_EMBEDDING_DIMENSIONS` | Vector dimensions | `1024` |
| `VOYAGE_BATCH_SIZE` | Batch size | `128` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## Embedding Process

1. **Receive Chunks**: Code chunks from processor service
2. **Prepare Input**: Format content with metadata
3. **Batch**: Group chunks for efficient API calls
4. **Embed**: Call Voyage AI API
5. **Store**: Update MongoDB with embeddings

### Input Format

Chunks are formatted as:
```
[language]: [file_path]
[signature or name]
[content]
```

This provides context for better embeddings.

## Running Locally

```bash
# Install dependencies
cd services/embedding-service
pip install -e ".[dev]"

# Set API key
export VOYAGE_API_KEY=pa-xxx

# Run with uvicorn
uvicorn app.main:app --reload --port 8003
```

## Docker

```bash
# Build
docker build -t ai-search/embedding-service:latest .

# Run
docker run -p 8003:8003 -e VOYAGE_API_KEY=pa-xxx ai-search/embedding-service:latest
```

## API Examples

### Embed Chunks

```bash
curl -X POST http://localhost:8003/embed \
  -H "Content-Type: application/json" \
  -d '{
    "chunks": [
      {
        "chunk_id": "...",
        "content": "def authenticate(user, password):\n    ...",
        "language": "python",
        "metadata": {"file_path": "auth.py"}
      }
    ]
  }'
```

Response:
```json
{
  "total": 1,
  "successful": 1,
  "failed": 0,
  "results": [
    {
      "chunk_id": "...",
      "success": true,
      "error": null
    }
  ]
}
```

### Embed Query

```bash
curl -X POST http://localhost:8003/embed/query \
  -H "Content-Type: application/json" \
  -d '{"query": "user authentication function"}'
```

Response:
```json
{
  "query": "user authentication function",
  "embedding": [0.123, -0.456, ...],
  "dimensions": 1024
}
```

### Rerank Results

```bash
curl -X POST http://localhost:8003/rerank \
  -H "Content-Type: application/json" \
  -d '{
    "query": "authentication",
    "documents": [
      "def login(user): ...",
      "def logout(): ...",
      "def authenticate(user, password): ..."
    ],
    "top_k": 2
  }'
```

Response:
```json
{
  "query": "authentication",
  "results": [
    {"index": 2, "score": 0.95, "document": "def authenticate..."},
    {"index": 0, "score": 0.72, "document": "def login..."}
  ]
}
```

### Re-embed All

```bash
# Re-embed all chunks
curl -X POST http://localhost:8003/reembed \
  -H "Content-Type: application/json" \
  -d '{}'

# Re-embed specific repository
curl -X POST http://localhost:8003/reembed \
  -H "Content-Type: application/json" \
  -d '{"repository_id": "..."}'
```

### Get Models

```bash
curl http://localhost:8003/models
```

Response:
```json
{
  "embedding_model": "voyage-code-3",
  "rerank_model": "rerank-2",
  "embedding_dimensions": 1024
}
```

## Batch Processing

The service batches embedding requests for efficiency:

- **Batch Size**: 128 chunks per API call
- **Concurrent Batches**: Up to 4 parallel requests
- **Retry Logic**: Automatic retry on transient failures

## Rate Limits

Voyage AI rate limits:
- Check your plan at https://dash.voyageai.com/

The service handles rate limits with:
- Exponential backoff
- Request queuing
- Progress tracking

## Testing

```bash
# Run tests
pytest tests/ -v

# With mocked API
pytest tests/ --mock-voyage
```

## Cost Optimization

- Batch chunks to minimize API calls
- Cache embeddings (stored in MongoDB)
- Re-embed only when necessary
- Use appropriate batch sizes
