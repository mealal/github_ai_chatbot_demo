# AI Search Architecture Guide

Comprehensive architecture documentation for the AI Search system.

## Table of Contents

1. [System Overview](#system-overview)
2. [Microservices Architecture](#microservices-architecture)
3. [Data Flow](#data-flow)
4. [Database Design](#database-design)
5. [Search Architecture](#search-architecture)
6. [Security Architecture](#security-architecture)
7. [Scalability Patterns](#scalability-patterns)

---

## System Overview

AI Search is a distributed microservices application that provides semantic code search and AI-powered chat capabilities across GitHub repositories.

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENTS                                         │
├─────────────────┬─────────────────┬─────────────────┬───────────────────────┤
│    Web UI       │   Claude Desktop │   API Clients   │   IDE Extensions      │
│   (React)       │      (MCP)       │   (REST/WS)     │                       │
└────────┬────────┴────────┬─────────┴────────┬────────┴───────────────────────┘
         │                 │                  │
         │     ┌───────────┴──────────────────┘
         │     │
         ▼     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           INGRESS / LOAD BALANCER                            │
└─────────────────────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              API GATEWAY                                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │    Auth     │  │ Rate Limit  │  │   Routing   │  │   Logging   │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
└─────────────────────────────────────────────────────────────────────────────┘
         │
         ├────────────────────┬────────────────────┬──────────────────┐
         │                    │                    │                  │
         ▼                    ▼                    ▼                  ▼
┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐  ┌───────────────┐
│  GitHub Sync    │  │  Search Service │  │  Chat Service   │  │  MCP Server   │
│    Service      │  │                 │  │                 │  │               │
└────────┬────────┘  └────────┬────────┘  └────────┬────────┘  └───────┬───────┘
         │                    │                    │                    │
         ▼                    │                    │                    │
┌─────────────────┐           │                    │                    │
│ Code Processor  │           │                    │                    │
│    Service      │           │                    │                    │
└────────┬────────┘           │                    │                    │
         │                    │                    │                    │
         ▼                    ▼                    ▼                    │
┌─────────────────────────────────────────────────────────────────────────────┐
│                          EMBEDDING SERVICE                                   │
│              (Voyage AI: voyage-code-3, rerank-2)                            │
└─────────────────────────────────────────────────────────────────────────────┘
         │                    │                    │                    │
         ▼                    ▼                    ▼                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            DATA LAYER                                        │
│  ┌──────────────────────────────┐  ┌──────────────────────────────┐        │
│  │       MongoDB Atlas          │  │           Redis               │        │
│  │  • Documents                 │  │  • Caching                    │        │
│  │  • Vector Search             │  │  • Message Queue              │        │
│  │  • Full-Text Search          │  │  • Rate Limiting              │        │
│  └──────────────────────────────┘  └──────────────────────────────┘        │
└─────────────────────────────────────────────────────────────────────────────┘
         │                                         │
         ▼                                         ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          EXTERNAL SERVICES                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│  │  GitHub API  │  │  Voyage AI   │  │   Anthropic  │  │    OpenAI    │    │
│  │              │  │  (Embeddings)│  │   (Claude)   │  │   (GPT-4)    │    │
│  └──────────────┘  └──────────────┘  └──────────────┘  └──────────────┘    │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Microservices Architecture

### Service Responsibilities

| Service | Responsibility | Dependencies |
|---------|----------------|--------------|
| **api-gateway** | Authentication, routing, rate limiting | Redis, MongoDB |
| **github-sync-service** | Repository discovery, file synchronization | GitHub API, MongoDB |
| **code-processor-service** | Code parsing, semantic chunking | Tree-sitter, MongoDB |
| **embedding-service** | Vector embeddings, reranking | Voyage AI, MongoDB |
| **search-service** | Hybrid search (vector + keyword) | MongoDB Atlas Search |
| **chat-service** | LLM conversations, context building | LLM APIs, Search Service |
| **mcp-server** | Model Context Protocol interface | Search Service |
| **web-ui** | React-based user interface | API Gateway |

### Service Communication

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        SERVICE COMMUNICATION PATTERNS                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Synchronous (HTTP/REST):                                                   │
│  ─────────────────────────                                                  │
│  • API Gateway → All services (request routing)                             │
│  • Chat Service → Search Service (context retrieval)                        │
│  • Search Service → Embedding Service (query embedding)                     │
│  • MCP Server → Search Service (tool execution)                             │
│                                                                             │
│  Asynchronous (Redis Streams):                                              │
│  ─────────────────────────────                                              │
│  • GitHub Sync → Code Processor (file processing jobs)                      │
│  • Code Processor → Embedding Service (embedding jobs)                      │
│                                                                             │
│  WebSocket:                                                                 │
│  ──────────                                                                 │
│  • Web UI ↔ API Gateway (streaming chat)                                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Port Assignments

| Service | Internal Port | External Port | Protocol |
|---------|---------------|---------------|----------|
| api-gateway | 8000 | 8080 | HTTP |
| github-sync-service | 8001 | - | HTTP |
| code-processor-service | 8002 | - | HTTP |
| embedding-service | 8003 | - | HTTP |
| search-service | 8004 | - | HTTP |
| chat-service | 8005 | - | HTTP |
| mcp-server | 8006 | 8006 | HTTP/SSE |
| web-ui | 80 | 3000/80 | HTTP |
| redis | 6379 | - | TCP |
| mongodb | 27017 | - | TCP |

---

## Data Flow

### Repository Synchronization Flow

```
┌──────────┐     ┌─────────────┐     ┌────────────────┐     ┌─────────────┐
│  Client  │────▶│ API Gateway │────▶│ GitHub Sync    │────▶│ GitHub API  │
└──────────┘     └─────────────┘     │    Service     │     └─────────────┘
                                     └───────┬────────┘
                                             │
                      ┌──────────────────────┼──────────────────────┐
                      │                      │                      │
                      ▼                      ▼                      ▼
              ┌───────────────┐      ┌───────────────┐      ┌───────────────┐
              │ Clone Repo    │      │ Scan Files    │      │ Update Status │
              │ to Temp Dir   │      │ & Filter      │      │ in MongoDB    │
              └───────┬───────┘      └───────┬───────┘      └───────────────┘
                      │                      │
                      ▼                      ▼
              ┌─────────────────────────────────────────────────────────────┐
              │                    Redis Streams                             │
              │                 (code.process.request)                       │
              └─────────────────────────────┬───────────────────────────────┘
                                            │
                                            ▼
                                    ┌───────────────┐
                                    │ Code Processor│
                                    │    Service    │
                                    └───────┬───────┘
                                            │
              ┌─────────────────────────────┼─────────────────────────────┐
              │                             │                             │
              ▼                             ▼                             ▼
      ┌───────────────┐            ┌───────────────┐            ┌───────────────┐
      │ Parse with    │            │ Extract       │            │ Create Code   │
      │ Tree-sitter   │            │ Functions,    │            │ Chunks        │
      │               │            │ Classes, etc  │            │               │
      └───────────────┘            └───────────────┘            └───────┬───────┘
                                                                        │
              ┌─────────────────────────────────────────────────────────┘
              │
              ▼
      ┌─────────────────────────────────────────────────────────────────┐
      │                         Redis Streams                            │
      │                      (embedding.request)                         │
      └─────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
                            ┌───────────────┐
                            │   Embedding   │
                            │    Service    │
                            └───────┬───────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
              ▼                     ▼                     ▼
      ┌───────────────┐    ┌───────────────┐    ┌───────────────┐
      │ Call Voyage   │    │ Generate 1024 │    │ Store in      │
      │ AI API        │    │ dim vectors   │    │ MongoDB Atlas │
      └───────────────┘    └───────────────┘    └───────────────┘
```

### Search Flow

```
┌──────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Client  │────▶│ API Gateway │────▶│   Search    │────▶│  Embedding  │
│          │     │             │     │   Service   │     │   Service   │
└──────────┘     └─────────────┘     └──────┬──────┘     └──────┬──────┘
                                            │                   │
                                            │   ┌───────────────┘
                                            │   │ Query Embedding
                                            │   │ (1024 dimensions)
                                            │   │
                                            ▼   ▼
                                    ┌───────────────────┐
                                    │   MongoDB Atlas   │
                                    │                   │
                                    │ ┌───────────────┐ │
                                    │ │ $vectorSearch │ │
                                    │ │ (Semantic)    │ │
                                    │ └───────┬───────┘ │
                                    │         │         │
                                    │ ┌───────────────┐ │
                                    │ │   $search     │ │
                                    │ │ (Full-Text)   │ │
                                    │ └───────┬───────┘ │
                                    │         │         │
                                    │ ┌───────────────┐ │
                                    │ │ $rankFusion   │ │
                                    │ │ (RRF Merge)   │ │
                                    │ └───────┬───────┘ │
                                    └─────────┼─────────┘
                                              │
                                              ▼
                                    ┌───────────────────┐
                                    │   Voyage AI       │
                                    │   Reranker        │
                                    │   (rerank-2)      │
                                    └───────────────────┘
                                              │
                                              ▼
                                    ┌───────────────────┐
                                    │  Final Results    │
                                    │  with Scores      │
                                    └───────────────────┘
```

### Chat Flow

```
┌──────────┐     ┌─────────────┐     ┌─────────────┐
│  Client  │────▶│ API Gateway │────▶│    Chat     │
│          │     │             │     │   Service   │
└──────────┘     └─────────────┘     └──────┬──────┘
                                            │
                 ┌──────────────────────────┤
                 │                          │
                 ▼                          ▼
         ┌───────────────┐          ┌───────────────┐
         │    Search     │          │  Conversation │
         │    Service    │          │   History     │
         └───────┬───────┘          │  (MongoDB)    │
                 │                  └───────────────┘
                 │
                 ▼
         ┌───────────────┐
         │ Relevant Code │
         │   Chunks      │
         └───────┬───────┘
                 │
                 ▼
         ┌───────────────────────────────────────┐
         │           Context Builder              │
         │                                        │
         │  • System Prompt                       │
         │  • Conversation History                │
         │  • Retrieved Code Context              │
         │  • User Query                          │
         └───────────────────┬───────────────────┘
                             │
                             ▼
         ┌───────────────────────────────────────┐
         │              LLM API                   │
         │  (Anthropic Claude / OpenAI / Ollama) │
         └───────────────────┬───────────────────┘
                             │
                             ▼
         ┌───────────────────────────────────────┐
         │         Response + Citations           │
         └───────────────────────────────────────┘
```

---

## Database Design

### MongoDB Collections

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            MongoDB Atlas                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌───────────────────┐     ┌───────────────────┐     ┌───────────────────┐ │
│  │   repositories    │     │      files        │     │   code_chunks     │ │
│  ├───────────────────┤     ├───────────────────┤     ├───────────────────┤ │
│  │ _id               │◀───┐│ _id               │◀───┐│ _id               │ │
│  │ github_id         │    ││ repository_id ────│────┘│ file_id ──────────│─┘
│  │ full_name         │    ││ path              │     │ repository_id     │
│  │ description       │    ││ filename          │     │ chunk_type        │
│  │ languages[]       │    ││ extension         │     │ name              │
│  │ topics[]          │    ││ language          │     │ content           │
│  │ stars             │    ││ size_bytes        │     │ start_line        │
│  │ forks             │    ││ content_hash      │     │ end_line          │
│  │ sync_status       │    ││ last_modified_at  │     │ language          │
│  │ last_sync_at      │    ││ commit_sha        │     │ embedding[1024]   │◀── Vector Index
│  │ file_count        │    ││ chunk_ids[]       │     │ metadata{}        │
│  │ chunk_count       │    │└───────────────────┘     │ created_at        │
│  └───────────────────┘    │                          └───────────────────┘
│           │               │                                   │
│           │               │                                   │
│  ┌────────┴──────────┐    │     ┌───────────────────┐        │
│  │    sync_jobs      │    │     │   conversations   │        │
│  ├───────────────────┤    │     ├───────────────────┤        │
│  │ _id               │    │     │ _id               │        │
│  │ repository_id ────│────┘     │ user_id           │        │
│  │ job_type          │          │ session_id        │        │
│  │ status            │          │ title             │        │
│  │ priority          │          │ messages[]        │────────┘
│  │ progress{}        │          │   └─ citations[]──│─ references chunks
│  │ started_at        │          │ context{}         │
│  │ completed_at      │          │ created_at        │
│  │ error_message     │          │ updated_at        │
│  └───────────────────┘          └───────────────────┘
│                                          │
│  ┌───────────────────┐                   │
│  │      users        │                   │
│  ├───────────────────┤                   │
│  │ _id ──────────────│───────────────────┘
│  │ email             │
│  │ name              │
│  │ password_hash     │
│  │ role              │
│  │ api_keys[]        │
│  │ is_active         │
│  └───────────────────┘
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Index Configuration

#### Vector Search Index (code_chunks)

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
      {"type": "filter", "path": "language"},
      {"type": "filter", "path": "chunk_type"},
      {"type": "filter", "path": "repository_id"}
    ]
  }
}
```

#### Full-Text Search Index (code_chunks)

```json
{
  "name": "code_search_index",
  "mappings": {
    "dynamic": false,
    "fields": {
      "content": {"type": "string", "analyzer": "lucene.standard"},
      "name": {"type": "string", "analyzer": "lucene.standard"},
      "language": {"type": "string", "analyzer": "lucene.keyword"},
      "metadata.file_path": {"type": "string", "analyzer": "lucene.standard"},
      "metadata.signature": {"type": "string", "analyzer": "lucene.standard"}
    }
  }
}
```

---

## Search Architecture

### Hybrid Search Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         HYBRID SEARCH PIPELINE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Input: "authentication middleware JWT validation"                          │
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ 1. QUERY PROCESSING                                                    │ │
│  │    • Generate embedding via Voyage AI (voyage-code-3)                  │ │
│  │    • Extract keywords for text search                                  │ │
│  │    • Apply filters (language, repository, chunk_type)                  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                    │                                        │
│              ┌─────────────────────┴─────────────────────┐                 │
│              │                                           │                  │
│              ▼                                           ▼                  │
│  ┌─────────────────────────┐             ┌─────────────────────────┐       │
│  │ 2a. VECTOR SEARCH       │             │ 2b. TEXT SEARCH         │       │
│  │     $vectorSearch       │             │     $search             │       │
│  │                         │             │                         │       │
│  │  • numCandidates: 100   │             │  • BM25 scoring         │       │
│  │  • limit: 20            │             │  • Field boosting:      │       │
│  │  • Cosine similarity    │             │    - name: 3x           │       │
│  │  • Pre-filter on lang   │             │    - content: 1x        │       │
│  └────────────┬────────────┘             │    - signature: 2x      │       │
│               │                          └────────────┬────────────┘       │
│               │                                       │                     │
│               └───────────────────┬───────────────────┘                    │
│                                   │                                         │
│                                   ▼                                         │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ 3. RANK FUSION ($rankFusion)                                          │ │
│  │                                                                        │ │
│  │    Reciprocal Rank Fusion (RRF):                                       │ │
│  │    score = Σ (weight / (k + rank))                                     │ │
│  │                                                                        │ │
│  │    • k = 60 (constant)                                                 │ │
│  │    • Vector weight: 1.0                                                │ │
│  │    • Text weight: 0.8                                                  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                   │                                         │
│                                   ▼                                         │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ 4. RERANKING (Voyage AI rerank-2)                                     │ │
│  │                                                                        │ │
│  │    • Cross-encoder neural model                                        │ │
│  │    • Query-document relevance scoring                                  │ │
│  │    • Top-k results refined                                             │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                   │                                         │
│                                   ▼                                         │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ 5. OUTPUT                                                              │ │
│  │    • Ranked results with scores                                        │ │
│  │    • Facets (language, repository, chunk_type counts)                  │ │
│  │    • Context snippets                                                  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Embedding Dimensions

| Model | Dimensions | Use Case |
|-------|------------|----------|
| voyage-code-3 | 1024 | Code embeddings |
| rerank-2 | N/A | Cross-encoder reranking |

---

## Security Architecture

### Authentication Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        AUTHENTICATION FLOW                                   │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Option 1: JWT Bearer Token                                                 │
│  ──────────────────────────                                                 │
│                                                                             │
│  ┌──────────┐  POST /auth/login   ┌─────────────┐                          │
│  │  Client  │────────────────────▶│ API Gateway │                          │
│  │          │  {email, password}  │             │                          │
│  │          │                     │  Validate   │                          │
│  │          │◀────────────────────│  Credentials│                          │
│  │          │  {access_token,     │             │                          │
│  │          │   refresh_token}    └─────────────┘                          │
│  │          │                                                               │
│  │          │  Authorization: Bearer <token>                                │
│  │          │────────────────────────────────────▶ Protected Endpoints      │
│  └──────────┘                                                               │
│                                                                             │
│  Token Structure (JWT):                                                     │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │ Header: {"alg": "HS256", "typ": "JWT"}                               │   │
│  │ Payload: {"sub": "user_id", "email": "...", "role": "user",          │   │
│  │           "exp": 1234567890, "type": "access"}                       │   │
│  │ Signature: HMACSHA256(header + payload, JWT_SECRET_KEY)              │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
│  Option 2: API Key                                                          │
│  ─────────────────                                                          │
│                                                                             │
│  ┌──────────┐  X-API-Key: ask_live_xxx  ┌─────────────┐                    │
│  │  Client  │──────────────────────────▶│ API Gateway │                    │
│  │          │                           │             │                    │
│  │          │                           │  Lookup Key │                    │
│  │          │                           │  Verify Hash│                    │
│  │          │◀──────────────────────────│  Check Scope│                    │
│  └──────────┘                           └─────────────┘                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Security Layers

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          SECURITY LAYERS                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Layer 1: Network Security                                                  │
│  ─────────────────────────                                                  │
│  • TLS encryption (cert-manager)                                            │
│  • Network Policies (pod-to-pod restrictions)                               │
│  • Ingress rate limiting                                                    │
│                                                                             │
│  Layer 2: Application Security                                              │
│  ─────────────────────────────                                              │
│  • JWT validation (15-min expiry)                                           │
│  • API key authentication (hashed storage)                                  │
│  • Rate limiting per IP (SlowAPI)                                           │
│  • CORS configuration                                                       │
│                                                                             │
│  Layer 3: Data Security                                                     │
│  ─────────────────────────                                                  │
│  • MongoDB Atlas TLS                                                        │
│  • Password hashing (bcrypt)                                                │
│  • Sensitive file filtering during sync                                     │
│  • Secrets management (External Secrets Operator)                           │
│                                                                             │
│  Layer 4: Container Security                                                │
│  ───────────────────────────                                                │
│  • Non-root containers (runAsUser: 1000)                                    │
│  • Read-only root filesystem                                                │
│  • No privilege escalation                                                  │
│  • Resource limits                                                          │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Scalability Patterns

### Horizontal Scaling

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     HORIZONTAL POD AUTOSCALER (HPA)                          │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌─────────────────┬─────────┬─────────┬────────────┬───────────────────┐  │
│  │ Service         │ Min Rep │ Max Rep │ CPU Target │ Memory Target     │  │
│  ├─────────────────┼─────────┼─────────┼────────────┼───────────────────┤  │
│  │ api-gateway     │ 2       │ 10      │ 70%        │ 80%               │  │
│  │ search-service  │ 2       │ 10      │ 60%        │ 80%               │  │
│  │ embedding-svc   │ 2       │ 6       │ 70%        │ -                 │  │
│  │ chat-service    │ 2       │ 8       │ 70%        │ 80%               │  │
│  │ github-sync     │ 1       │ 3       │ 80%        │ -                 │  │
│  │ code-processor  │ 2       │ 8       │ 70%        │ -                 │  │
│  │ mcp-server      │ 2       │ 4       │ 70%        │ -                 │  │
│  └─────────────────┴─────────┴─────────┴────────────┴───────────────────┘  │
│                                                                             │
│  Scaling Triggers:                                                          │
│  • CPU utilization above threshold                                          │
│  • Memory utilization above threshold                                       │
│  • Custom metrics (queue depth, request latency)                            │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Caching Strategy

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           CACHING LAYERS                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ Redis Cache                                                            │ │
│  │                                                                        │ │
│  │ • Query embeddings (TTL: 1 hour)                                       │ │
│  │   Key: embed:{hash(query)}                                             │ │
│  │   Value: [1024 float vector]                                           │ │
│  │                                                                        │ │
│  │ • Search results (TTL: 5 minutes)                                      │ │
│  │   Key: search:{hash(query+filters)}                                    │ │
│  │   Value: [result IDs + scores]                                         │ │
│  │                                                                        │ │
│  │ • Rate limit counters (TTL: 1 minute)                                  │ │
│  │   Key: ratelimit:{ip}:{endpoint}                                       │ │
│  │   Value: request count                                                 │ │
│  │                                                                        │ │
│  │ • Session data (TTL: 15 minutes)                                       │ │
│  │   Key: session:{session_id}                                            │ │
│  │   Value: user context                                                  │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐ │
│  │ MongoDB Atlas Caching                                                  │ │
│  │                                                                        │ │
│  │ • WiredTiger cache (50% of RAM)                                        │ │
│  │ • Index caching (automatic)                                            │ │
│  │ • Vector index in memory                                               │ │
│  └───────────────────────────────────────────────────────────────────────┘ │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Message Queue Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      REDIS STREAMS MESSAGE QUEUE                             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  Stream: github.sync.request                                                │
│  ────────────────────────────                                               │
│  Producer: API Gateway                                                      │
│  Consumer: GitHub Sync Service                                              │
│  Message: {repository_id, sync_type, priority}                              │
│                                                                             │
│  Stream: code.process.request                                               │
│  ────────────────────────────                                               │
│  Producer: GitHub Sync Service                                              │
│  Consumer: Code Processor Service (consumer group)                          │
│  Message: {file_id, repository_id, content, language}                       │
│                                                                             │
│  Stream: embedding.request                                                  │
│  ─────────────────────────                                                  │
│  Producer: Code Processor Service                                           │
│  Consumer: Embedding Service (consumer group)                               │
│  Message: {chunk_id, content, language}                                     │
│                                                                             │
│  Consumer Groups enable:                                                    │
│  • Load balancing across multiple consumers                                 │
│  • Message acknowledgment                                                   │
│  • Failed message retry                                                     │
│  • Exactly-once processing                                                  │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Technology Decisions

### Why MongoDB Atlas?

| Requirement | MongoDB Atlas Feature |
|-------------|----------------------|
| Document storage | Native JSON documents |
| Vector search | Atlas Vector Search (native) |
| Full-text search | Atlas Search (Lucene-based) |
| Hybrid search | $rankFusion aggregation |
| Scalability | Automatic sharding |
| Managed service | Zero-ops, automatic backups |

### Why Voyage AI?

| Requirement | Voyage AI Feature |
|-------------|------------------|
| Code understanding | voyage-code-3 (code-optimized) |
| High dimensionality | 1024 dimensions |
| Reranking | rerank-2 neural model |
| Multi-language | 30+ programming languages |

### Why Microservices?

| Benefit | Implementation |
|---------|----------------|
| Independent scaling | HPA per service |
| Technology flexibility | Python, TypeScript |
| Fault isolation | Circuit breakers |
| Team autonomy | Service ownership |
| Deployment flexibility | Independent releases |
