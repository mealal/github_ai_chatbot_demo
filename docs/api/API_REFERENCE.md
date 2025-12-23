# AI Search API Reference

Complete REST API documentation for AI Search.

**Base URL**: `http://localhost:8000` (local) or your deployed domain

**API Version**: v1

**Authentication**: JWT Bearer token or API Key

---

## Table of Contents

1. [Authentication](#authentication)
2. [Repositories](#repositories)
3. [Search](#search)
4. [Chat](#chat)
5. [Health](#health)
6. [Error Handling](#error-handling)
7. [Rate Limiting](#rate-limiting)

---

## Authentication

All endpoints (except health checks) require authentication via:
- **JWT Bearer Token**: `Authorization: Bearer <access_token>`
- **API Key**: `X-API-Key: <api_key>`

### Register User

Create a new user account.

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "email": "user@example.com",
  "name": "John Doe",
  "password": "securepassword123"
}
```

**Request Body**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `email` | string | Yes | Valid email address |
| `name` | string | Yes | User's display name (2-100 chars) |
| `password` | string | Yes | Password (8-100 chars) |

**Response** `201 Created`

```json
{
  "id": "507f1f77bcf86cd799439011",
  "email": "user@example.com",
  "name": "John Doe",
  "role": "user",
  "created_at": "2024-01-15T10:30:00Z"
}
```

**Errors**

| Status | Description |
|--------|-------------|
| `409 Conflict` | Email already registered |
| `422 Unprocessable Entity` | Validation error |

---

### Login

Authenticate and receive access tokens.

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "securepassword123"
}
```

**Response** `200 OK`

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 900
}
```

**Errors**

| Status | Description |
|--------|-------------|
| `401 Unauthorized` | Invalid credentials |
| `403 Forbidden` | Account disabled |

---

### Refresh Token

Get new access token using refresh token.

```http
POST /api/v1/auth/refresh
Content-Type: application/json

{
  "refresh_token": "eyJhbGciOiJIUzI1NiIs..."
}
```

**Response** `200 OK`

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 900
}
```

---

### Get Current User

Get authenticated user's information.

```http
GET /api/v1/auth/me
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "id": "507f1f77bcf86cd799439011",
  "email": "user@example.com",
  "name": "John Doe",
  "role": "user",
  "created_at": "2024-01-15T10:30:00Z"
}
```

---

### Create API Key

Create a new API key for programmatic access.

```http
POST /api/v1/auth/api-keys
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "name": "My Integration",
  "scopes": ["read", "write"]
}
```

**Request Body**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | Yes | Key name (1-100 chars) |
| `scopes` | string[] | No | Permissions (default: `["read"]`) |

**Response** `201 Created`

```json
{
  "key_id": "key_abc123",
  "name": "My Integration",
  "key": "ask_live_xxxxxxxxxxxxx",
  "prefix": "ask_live_xxx",
  "scopes": ["read", "write"],
  "created_at": "2024-01-15T10:30:00Z"
}
```

> **Important**: The full `key` is only shown once. Store it securely.

---

### List API Keys

List all API keys for current user.

```http
GET /api/v1/auth/api-keys
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
[
  {
    "key_id": "key_abc123",
    "name": "My Integration",
    "prefix": "ask_live_xxx",
    "scopes": ["read", "write"],
    "created_at": "2024-01-15T10:30:00Z",
    "last_used_at": "2024-01-16T08:00:00Z",
    "is_active": true
  }
]
```

---

### Revoke API Key

Revoke an API key.

```http
DELETE /api/v1/auth/api-keys/{key_id}
Authorization: Bearer <access_token>
```

**Response** `204 No Content`

---

## Repositories

### List Repositories

Get all indexed repositories.

```http
GET /api/v1/repositories?page=1&page_size=20
Authorization: Bearer <access_token>
```

**Query Parameters**

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | int | 1 | Page number |
| `page_size` | int | 20 | Items per page (max 100) |

**Response** `200 OK`

```json
{
  "repositories": [
    {
      "id": "507f1f77bcf86cd799439011",
      "name": "UnrealEngine",
      "full_name": "EpicGames/UnrealEngine",
      "description": "Unreal Engine source code",
      "url": "https://github.com/EpicGames/UnrealEngine",
      "languages": ["C++", "C#", "Python"],
      "stars": 12500,
      "forks": 3200,
      "sync_status": "completed",
      "last_sync_at": "2024-01-15T10:30:00Z",
      "file_count": 45000,
      "chunk_count": 125000
    }
  ],
  "total": 50,
  "page": 1,
  "page_size": 20
}
```

---

### Get Repository

Get repository details by ID.

```http
GET /api/v1/repositories/{repository_id}
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "id": "507f1f77bcf86cd799439011",
  "name": "UnrealEngine",
  "full_name": "EpicGames/UnrealEngine",
  "description": "Unreal Engine source code",
  "url": "https://github.com/EpicGames/UnrealEngine",
  "clone_url": "https://github.com/EpicGames/UnrealEngine.git",
  "default_branch": "main",
  "languages": ["C++", "C#", "Python"],
  "topics": ["game-engine", "unreal"],
  "stars": 12500,
  "forks": 3200,
  "sync_status": "completed",
  "last_sync_at": "2024-01-15T10:30:00Z",
  "last_commit_sha": "abc123def456",
  "file_count": 45000,
  "chunk_count": 125000
}
```

---

### Discover Repositories

Discover new repositories from GitHub organization.

```http
POST /api/v1/repositories/discover
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "force_refresh": false
}
```

**Request Body**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `force_refresh` | bool | false | Re-fetch all repos from GitHub |

**Response** `200 OK`

```json
{
  "discovered": 15,
  "new_repositories": 3,
  "updated_repositories": 12
}
```

---

### Sync Repository

Trigger synchronization for a repository.

```http
POST /api/v1/repositories/{repository_id}/sync
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "sync_type": "full",
  "priority": 5
}
```

**Request Body**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `sync_type` | string | "full" | `full` or `incremental` |
| `priority` | int | 5 | Priority 1-10 (higher = more urgent) |

**Response** `202 Accepted`

```json
{
  "job_id": "507f1f77bcf86cd799439012",
  "repository_id": "507f1f77bcf86cd799439011",
  "status": "pending",
  "message": "Sync job queued"
}
```

**Errors**

| Status | Description |
|--------|-------------|
| `404 Not Found` | Repository not found |
| `409 Conflict` | Sync already in progress or pending |

---

### Get Sync Status

Get synchronization status for a repository.

```http
GET /api/v1/repositories/{repository_id}/sync/status
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "repository_id": "507f1f77bcf86cd799439011",
  "status": "syncing",
  "progress_percentage": 45.5,
  "total_files": 1000,
  "processed_files": 455,
  "failed_files": 2,
  "started_at": "2024-01-15T10:30:00Z",
  "estimated_completion": "2024-01-15T10:45:00Z"
}
```

**Status Values**

| Status | Description |
|--------|-------------|
| `not_synced` | Never synchronized |
| `pending` | Sync job queued |
| `syncing` | Sync in progress |
| `completed` | Sync completed successfully |
| `failed` | Sync failed |

---

### Sync All Repositories

Trigger synchronization for all repositories.

```http
POST /api/v1/repositories/sync-all
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "sync_type": "incremental",
  "priority": 3
}
```

**Response** `202 Accepted`

```json
{
  "jobs_created": 15,
  "repository_ids": ["id1", "id2", "..."]
}
```

---

### Get Repository Statistics

Get detailed statistics for a repository.

```http
GET /api/v1/repositories/{repository_id}/stats
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "repository_id": "507f1f77bcf86cd799439011",
  "file_count": 45000,
  "chunk_count": 125000,
  "languages": {
    "cpp": 85000,
    "csharp": 25000,
    "python": 15000
  },
  "chunk_types": {
    "function": 80000,
    "class": 20000,
    "module": 15000,
    "block": 10000
  }
}
```

---

## Search

### Search Code

Execute code search across repositories.

```http
POST /api/v1/search
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "query": "authentication middleware",
  "search_type": "hybrid",
  "filters": {
    "repositories": ["EpicGames/UnrealEngine"],
    "languages": ["cpp", "python"],
    "chunk_types": ["function", "class"]
  },
  "limit": 10,
  "offset": 0,
  "rerank": true,
  "include_context": true
}
```

**Request Body**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `query` | string | Required | Search query (1-1000 chars) |
| `search_type` | string | "hybrid" | `semantic`, `keyword`, or `hybrid` |
| `filters.repositories` | string[] | [] | Filter by repository names |
| `filters.languages` | string[] | [] | Filter by programming languages |
| `filters.chunk_types` | string[] | [] | Filter by chunk types |
| `filters.file_extensions` | string[] | [] | Filter by file extensions |
| `limit` | int | 10 | Max results (1-50) |
| `offset` | int | 0 | Results offset |
| `rerank` | bool | true | Apply Voyage AI reranking |
| `include_context` | bool | true | Include surrounding code context |

**Response** `200 OK`

```json
{
  "query": "authentication middleware",
  "total_results": 42,
  "search_time_ms": 156.7,
  "results": [
    {
      "chunk_id": "507f1f77bcf86cd799439013",
      "score": 0.92,
      "rerank_score": 0.95,
      "content": "def authenticate_request(request):\n    \"\"\"Authenticate incoming request.\"\"\"...",
      "chunk_type": "function",
      "name": "authenticate_request",
      "file_path": "src/middleware/auth.py",
      "repository": "EpicGames/UnrealEngine",
      "language": "python",
      "start_line": 45,
      "end_line": 78,
      "context": {
        "before": "# Authentication module\n\n",
        "after": "\n\ndef validate_token(token):..."
      },
      "metadata": {
        "signature": "def authenticate_request(request: Request) -> bool",
        "docstring": "Authenticate incoming request using JWT token."
      }
    }
  ],
  "facets": {
    "languages": [
      {"name": "python", "count": 25},
      {"name": "cpp", "count": 17}
    ],
    "repositories": [
      {"name": "EpicGames/UnrealEngine", "count": 42}
    ],
    "chunk_types": [
      {"name": "function", "count": 30},
      {"name": "class", "count": 12}
    ]
  }
}
```

---

### Semantic Search

Vector-only search using embeddings.

```http
POST /api/v1/search/semantic
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "query": "how to handle user authentication",
  "limit": 10
}
```

Same request/response format as [Search Code](#search-code).

---

### Hybrid Search

Combined vector + keyword search.

```http
POST /api/v1/search/hybrid
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "query": "JWT token validation",
  "limit": 10
}
```

Same request/response format as [Search Code](#search-code).

---

### Get Suggestions

Get autocomplete suggestions.

```http
GET /api/v1/search/suggestions?q=auth
Authorization: Bearer <access_token>
```

**Query Parameters**

| Parameter | Type | Description |
|-----------|------|-------------|
| `q` | string | Partial query (min 2 chars) |

**Response** `200 OK`

```json
{
  "suggestions": [
    "auth function",
    "auth class",
    "auth implementation",
    "how to auth",
    "auth example"
  ]
}
```

---

## Chat

### Create Conversation

Create a new chat conversation.

```http
POST /api/v1/chat/conversations
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "context": {
    "max_results": 5,
    "repositories": ["EpicGames/UnrealEngine"],
    "languages": ["cpp"]
  }
}
```

**Request Body**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `context.max_results` | int | 5 | Max search results for context (1-20) |
| `context.repositories` | string[] | [] | Limit to specific repositories |
| `context.languages` | string[] | [] | Limit to specific languages |

**Response** `201 Created`

```json
{
  "id": "507f1f77bcf86cd799439014",
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "title": null,
  "messages": [],
  "context": {
    "max_results": 5,
    "repositories": ["EpicGames/UnrealEngine"],
    "languages": ["cpp"]
  },
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:30:00Z"
}
```

---

### List Conversations

Get user's conversation history.

```http
GET /api/v1/chat/conversations?page=1&page_size=20
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "conversations": [
    {
      "id": "507f1f77bcf86cd799439014",
      "session_id": "550e8400-e29b-41d4-a716-446655440000",
      "title": "Authentication implementation",
      "message_count": 5,
      "created_at": "2024-01-15T10:30:00Z",
      "updated_at": "2024-01-15T11:00:00Z"
    }
  ],
  "total": 15,
  "page": 1,
  "page_size": 20
}
```

---

### Get Conversation

Get conversation with full message history.

```http
GET /api/v1/chat/conversations/{conversation_id}
Authorization: Bearer <access_token>
```

**Response** `200 OK`

```json
{
  "id": "507f1f77bcf86cd799439014",
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Authentication implementation",
  "messages": [
    {
      "id": "msg_001",
      "role": "user",
      "content": "How does authentication work in the codebase?",
      "citations": [],
      "timestamp": "2024-01-15T10:30:00Z"
    },
    {
      "id": "msg_002",
      "role": "assistant",
      "content": "Based on the codebase, authentication is implemented using JWT tokens...",
      "citations": [
        {
          "chunk_id": "507f1f77bcf86cd799439013",
          "file_path": "src/middleware/auth.py",
          "repository": "EpicGames/UnrealEngine",
          "start_line": 45,
          "end_line": 78,
          "relevance_score": 0.95,
          "snippet": "def authenticate_request(request):..."
        }
      ],
      "timestamp": "2024-01-15T10:30:05Z"
    }
  ],
  "context": {
    "max_results": 5,
    "repositories": ["EpicGames/UnrealEngine"],
    "languages": ["cpp"]
  },
  "created_at": "2024-01-15T10:30:00Z",
  "updated_at": "2024-01-15T10:30:05Z"
}
```

---

### Send Message

Send a message and receive AI response.

```http
POST /api/v1/chat/conversations/{conversation_id}/messages
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "content": "How does the authentication middleware validate tokens?",
  "context_settings": {
    "max_results": 10,
    "repositories": [],
    "languages": ["python"]
  }
}
```

**Request Body**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `content` | string | Yes | User message (1-10000 chars) |
| `context_settings` | object | No | Override context settings |

**Response** `200 OK`

```json
{
  "id": "msg_003",
  "role": "assistant",
  "content": "The authentication middleware validates tokens by...\n\n```python\ndef validate_token(token):\n    ...\n```\n\nAs shown in the code above...",
  "citations": [
    {
      "chunk_id": "507f1f77bcf86cd799439015",
      "file_path": "src/middleware/auth.py",
      "repository": "EpicGames/UnrealEngine",
      "start_line": 80,
      "end_line": 120,
      "relevance_score": 0.93,
      "snippet": "def validate_token(token):..."
    }
  ],
  "timestamp": "2024-01-15T10:35:00Z"
}
```

---

### Delete Conversation

Delete a conversation.

```http
DELETE /api/v1/chat/conversations/{conversation_id}
Authorization: Bearer <access_token>
```

**Response** `204 No Content`

---

### WebSocket Chat (Streaming)

Real-time streaming chat responses.

```
WS /api/v1/chat/ws/{conversation_id}
```

**Client Message**

```json
{
  "type": "message",
  "content": "Explain the authentication flow"
}
```

**Server Messages**

```json
// Stream start
{"type": "message_start", "conversation_id": "..."}

// Content chunks (streamed)
{"type": "content_delta", "delta": "The authentication"}
{"type": "content_delta", "delta": " flow works by..."}

// Citations (after content)
{"type": "citations", "citations": [...]}

// Stream end
{"type": "message_complete", "message_id": "msg_004"}
```

---

## Health

### Liveness Check

Basic health check.

```http
GET /health
```

**Response** `200 OK`

```json
{
  "status": "healthy",
  "service": "api-gateway",
  "version": "0.1.0"
}
```

---

### Readiness Check

Detailed readiness with dependencies.

```http
GET /health/ready
```

**Response** `200 OK`

```json
{
  "status": "ready",
  "checks": {
    "mongodb": "connected",
    "redis": "connected"
  }
}
```

---

## Error Handling

All errors follow a consistent format:

```json
{
  "detail": "Error message description",
  "error_code": "SPECIFIC_ERROR_CODE"
}
```

### HTTP Status Codes

| Status | Description |
|--------|-------------|
| `200 OK` | Success |
| `201 Created` | Resource created |
| `202 Accepted` | Request accepted (async processing) |
| `204 No Content` | Success (no body) |
| `400 Bad Request` | Invalid request format |
| `401 Unauthorized` | Missing or invalid authentication |
| `403 Forbidden` | Insufficient permissions |
| `404 Not Found` | Resource not found |
| `409 Conflict` | Resource conflict |
| `422 Unprocessable Entity` | Validation error |
| `429 Too Many Requests` | Rate limit exceeded |
| `500 Internal Server Error` | Server error |
| `503 Service Unavailable` | Dependent service unavailable |

### Validation Errors

```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```

---

## Rate Limiting

API requests are rate-limited per IP address.

| Endpoint Group | Limit |
|---------------|-------|
| Authentication | 10 requests/minute |
| Search | 60 requests/minute |
| Chat | 30 requests/minute |
| Repositories | 30 requests/minute |

**Rate Limit Headers**

```http
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 58
X-RateLimit-Reset: 1705312800
```

**Rate Limit Exceeded Response** `429 Too Many Requests`

```json
{
  "error": "rate_limit_exceeded",
  "message": "Too many requests. Please try again later.",
  "retry_after": "60"
}
```

---

## SDKs and Examples

### cURL Examples

```bash
# Login and get token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"pass"}' \
  | jq -r '.access_token')

# Search code
curl -X POST http://localhost:8000/api/v1/search \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query":"authentication handler","limit":5}'

# Create conversation and chat
CONV_ID=$(curl -s -X POST http://localhost:8000/api/v1/chat/conversations \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}' | jq -r '.id')

curl -X POST "http://localhost:8000/api/v1/chat/conversations/$CONV_ID/messages" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"How does authentication work?"}'
```

### Python Example

```python
import httpx

BASE_URL = "http://localhost:8000"

# Login
response = httpx.post(f"{BASE_URL}/api/v1/auth/login", json={
    "email": "user@example.com",
    "password": "password"
})
token = response.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# Search
results = httpx.post(
    f"{BASE_URL}/api/v1/search",
    headers=headers,
    json={"query": "authentication", "limit": 10}
).json()

for result in results["results"]:
    print(f"{result['file_path']}:{result['start_line']} - {result['name']}")
```

### JavaScript/TypeScript Example

```typescript
const BASE_URL = "http://localhost:8000";

// Login
const loginResponse = await fetch(`${BASE_URL}/api/v1/auth/login`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "user@example.com", password: "password" }),
});
const { access_token } = await loginResponse.json();

// Search
const searchResponse = await fetch(`${BASE_URL}/api/v1/search`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${access_token}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({ query: "authentication", limit: 10 }),
});
const results = await searchResponse.json();
```
