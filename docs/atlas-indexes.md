# MongoDB Atlas Index Configuration

This document describes the required MongoDB Atlas indexes for the hybrid search functionality.

## Required Indexes

### 1. Vector Search Index

Create this index in MongoDB Atlas for semantic/vector search using `$vectorSearch`.

**Index Name:** `code_vector_index`
**Collection:** `code_chunks`

```json
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": 1024,
      "similarity": "cosine"
    },
    {
      "type": "filter",
      "path": "language"
    },
    {
      "type": "filter",
      "path": "chunk_type"
    },
    {
      "type": "filter",
      "path": "repository_id"
    }
  ]
}
```

### 2. Atlas Search Index (Full-Text)

Create this index for full-text search using `$search` operator.

**Index Name:** `code_search_index`
**Collection:** `code_chunks`

```json
{
  "mappings": {
    "dynamic": false,
    "fields": {
      "content": {
        "type": "string",
        "analyzer": "lucene.standard",
        "searchAnalyzer": "lucene.standard"
      },
      "name": {
        "type": "string",
        "analyzer": "lucene.standard"
      },
      "language": {
        "type": "string",
        "analyzer": "lucene.keyword"
      },
      "chunk_type": {
        "type": "string",
        "analyzer": "lucene.keyword"
      },
      "metadata": {
        "type": "document",
        "fields": {
          "signature": {
            "type": "string",
            "analyzer": "lucene.standard"
          },
          "docstring": {
            "type": "string",
            "analyzer": "lucene.standard"
          },
          "file_path": {
            "type": "string",
            "analyzer": "lucene.standard"
          }
        }
      }
    }
  }
}
```

## Creating Indexes via MongoDB Atlas UI

1. Go to your MongoDB Atlas cluster
2. Navigate to **Search** tab
3. Click **Create Search Index**
4. Choose **JSON Editor**
5. Select the `code_chunks` collection
6. Paste the appropriate index definition
7. Name the index as specified above
8. Click **Create Search Index**

## Creating Indexes via Atlas CLI

```bash
# Create Vector Search Index
atlas clusters search indexes create code_vector_index \
  --clusterName <cluster-name> \
  --db epicgames_code_search \
  --collection code_chunks \
  --file vector-index.json

# Create Atlas Search Index
atlas clusters search indexes create code_search_index \
  --clusterName <cluster-name> \
  --db epicgames_code_search \
  --collection code_chunks \
  --file search-index.json
```

## Hybrid Search Architecture

The hybrid search combines two search methods using MongoDB 8.0+ `$rankFusion`:

```
┌─────────────────────────────────────────────────────────────┐
│                     Hybrid Search Query                      │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
┌─────────────────────────┐     ┌─────────────────────────┐
│    $vectorSearch        │     │       $search           │
│  (Semantic Search)      │     │   (Full-Text Search)    │
│                         │     │                         │
│  - Voyage AI embeddings │     │  - BM25 ranking         │
│  - Cosine similarity    │     │  - Field boosting       │
│  - 1024 dimensions      │     │  - Compound queries     │
└─────────────────────────┘     └─────────────────────────┘
              │                               │
              └───────────────┬───────────────┘
                              ▼
              ┌─────────────────────────────┐
              │        $rankFusion          │
              │                             │
              │  Reciprocal Rank Fusion     │
              │  score = Σ(w / (60 + rank)) │
              │                             │
              │  Vector weight: 1.0         │
              │  Text weight: 0.8           │
              └─────────────────────────────┘
                              │
                              ▼
              ┌─────────────────────────────┐
              │     Voyage AI Reranker      │
              │     (Optional, rerank-2)    │
              └─────────────────────────────┘
                              │
                              ▼
              ┌─────────────────────────────┐
              │      Final Results          │
              └─────────────────────────────┘
```

## Fallback Behavior

If `$rankFusion` fails (e.g., missing search index), the system falls back to:

1. **Manual RRF**: Executes vector and Atlas Search separately, then combines using the RRF formula
2. **Text-only**: If embeddings fail, uses only Atlas Search (`$search`)

**Note**: The system requires MongoDB Atlas with Search capabilities. The legacy `$text` operator is not used.

## Performance Considerations

- Vector search index size depends on embedding dimensions (1024 * 4 bytes per document)
- Atlas Search indexes are automatically distributed across cluster nodes
- Use filters on vector search to reduce candidate pool
- Consider limiting `numCandidates` for faster (but less accurate) results

## Voyage AI Integration

The system uses Voyage AI for:
- **voyage-code-3**: Code-optimized embeddings (1024 dimensions)
- **rerank-2**: Neural reranking for final result refinement

Both are configured in the embedding service and called via internal HTTP.
