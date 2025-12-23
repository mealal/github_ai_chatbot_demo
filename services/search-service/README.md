# Search Service

Executes code search queries using vector search, keyword search, and hybrid approaches with MongoDB Atlas.

## Overview

The Search Service provides:

- **Vector Search**: Semantic similarity using embeddings
- **Keyword Search**: Full-text search with Atlas Search
- **Hybrid Search**: Combined vector + keyword with rank fusion
- **Reranking**: Optional result reranking for better relevance
- **Filtering**: Language, repository, and chunk type filters
- **Faceting**: Aggregated counts for filtering UI

## Port

- **Default**: 8004

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/search` | POST | Execute search query |
| `/index/status` | GET | Get index status |
| `/index/ensure` | POST | Create/verify indexes |

## Project Structure

```
search-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   └── services/
│       ├── __init__.py
│       ├── vector_search.py  # Vector search implementation
│       ├── hybrid_search.py  # Hybrid search logic
│       └── index_manager.py  # Index management
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Search Types

### Semantic Search

Uses MongoDB `$vectorSearch` to find similar code:

```json
{"search_type": "semantic", "query": "user authentication"}
```

### Keyword Search

Uses MongoDB Atlas Search for exact matches:

```json
{"search_type": "keyword", "query": "authenticate_user"}
```

### Hybrid Search (Default)

Combines both approaches using Reciprocal Rank Fusion:

```json
{"search_type": "hybrid", "query": "authenticate user function"}
```

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `SERVICE_HOST` | Host to bind | `0.0.0.0` |
| `SERVICE_PORT` | Port to bind | `8004` |
| `SEARCH_DEFAULT_LIMIT` | Default result limit | `10` |
| `SEARCH_MAX_LIMIT` | Maximum result limit | `50` |
| `SEARCH_VECTOR_WEIGHT` | Vector search weight | `1.0` |
| `SEARCH_TEXT_WEIGHT` | Text search weight | `0.8` |
| `SEARCH_NUM_CANDIDATES_MULTIPLIER` | Vector search candidates | `10` |
| `SERVICE_EMBEDDING_URL` | Embedding service URL | `http://embedding-service:8003` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## MongoDB Indexes

The service requires these Atlas indexes:

### Vector Search Index

```json
{
  "name": "code_vector_index",
  "type": "vectorSearch",
  "definition": {
    "fields": [
      {
        "type": "vector",
        "path": "embedding",
        "numDimensions": 1024,
        "similarity": "cosine"
      },
      {"type": "filter", "path": "repository_id"},
      {"type": "filter", "path": "language"},
      {"type": "filter", "path": "chunk_type"}
    ]
  }
}
```

### Full-Text Search Index

```json
{
  "name": "code_search_index",
  "type": "search",
  "definition": {
    "mappings": {
      "dynamic": false,
      "fields": {
        "content": {"type": "string", "analyzer": "lucene.standard"},
        "name": {"type": "string", "analyzer": "lucene.standard"},
        "metadata.signature": {"type": "string"},
        "metadata.docstring": {"type": "string"}
      }
    }
  }
}
```

## Running Locally

```bash
# Install dependencies
cd services/search-service
pip install -e ".[dev]"

# Run with uvicorn
uvicorn app.main:app --reload --port 8004
```

## Docker

```bash
# Build
docker build -t ai-search/search-service:latest .

# Run
docker run -p 8004:8004 --env-file .env ai-search/search-service:latest
```

## API Examples

### Search

```bash
curl -X POST http://localhost:8004/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "authentication middleware",
    "search_type": "hybrid",
    "filters": {
      "languages": ["python"],
      "repositories": ["UnrealEngine"]
    },
    "limit": 10,
    "rerank": true
  }'
```

Response:
```json
{
  "query": "authentication middleware",
  "total_results": 42,
  "search_time_ms": 156.3,
  "results": [
    {
      "chunk_id": "...",
      "score": 0.95,
      "rerank_score": 0.98,
      "content": "def authenticate_request(request):\n    ...",
      "chunk_type": "function",
      "name": "authenticate_request",
      "file_path": "src/middleware/auth.py",
      "repository": "UnrealEngine",
      "language": "python",
      "start_line": 45,
      "end_line": 78,
      "metadata": {
        "signature": "def authenticate_request(request: Request) -> User",
        "docstring": "Authenticate incoming request."
      }
    }
  ],
  "facets": {
    "languages": [{"name": "python", "count": 35}],
    "repositories": [{"name": "UnrealEngine", "count": 42}],
    "chunk_types": [{"name": "function", "count": 30}]
  }
}
```

### Index Status

```bash
curl http://localhost:8004/index/status
```

Response:
```json
{
  "vector_index": {
    "name": "code_vector_index",
    "status": "ready"
  },
  "search_index": {
    "name": "code_search_index",
    "status": "ready"
  },
  "document_stats": {
    "total_chunks": 150000,
    "with_embeddings": 150000
  }
}
```

### Ensure Indexes

```bash
curl -X POST http://localhost:8004/index/ensure
```

## Search Pipeline

1. **Parse Query**: Extract keywords and intent
2. **Generate Embedding**: Call embedding service for query vector
3. **Execute Searches**: Run vector and/or keyword search
4. **Rank Fusion**: Combine results using RRF
5. **Rerank** (optional): Use Voyage AI reranker
6. **Build Response**: Format results with facets

## Filters

| Filter | Description |
|--------|-------------|
| `repositories` | Filter by repository names |
| `languages` | Filter by programming languages |
| `chunk_types` | Filter by chunk type (function, class, etc.) |
| `file_extensions` | Filter by file extension |

## Performance

Tips for better search performance:

- Use filters to narrow search space
- Reduce `numCandidates` for faster (less accurate) results
- Enable caching with Redis
- Consider disabling reranking for real-time use

## Testing

```bash
# Run tests
pytest tests/ -v

# With coverage
pytest tests/ --cov=app --cov-report=html
```

## Troubleshooting

### "Index not found" Error

Run `/index/ensure` endpoint or create indexes in MongoDB Atlas UI.

### Empty Results

1. Check if repository is synced and has chunks
2. Verify embeddings exist in chunks
3. Test with keyword search to isolate issue

### Slow Queries

1. Reduce `numCandidates` multiplier
2. Add filters to narrow results
3. Check MongoDB Atlas performance metrics
