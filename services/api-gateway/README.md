# API Gateway

Central entry point for all AI Search API requests. Handles authentication, rate limiting, and routes requests to backend services.

## Overview

The API Gateway is a FastAPI application that provides:

- **Authentication**: JWT token and API key authentication
- **Rate Limiting**: Per-user and global rate limits using SlowAPI
- **Request Routing**: Proxies requests to internal microservices
- **CORS Handling**: Cross-origin resource sharing for web clients
- **Request Logging**: Structured logging with request IDs

## Port

- **Default**: 8000

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/api/v1/auth/register` | POST | User registration |
| `/api/v1/auth/login` | POST | User login |
| `/api/v1/auth/refresh` | POST | Refresh access token |
| `/api/v1/auth/api-keys` | GET/POST | API key management |
| `/api/v1/repositories` | GET | List repositories |
| `/api/v1/repositories/{id}` | GET | Get repository |
| `/api/v1/repositories/sync` | POST | Trigger sync |
| `/api/v1/search` | POST | Code search |
| `/api/v1/chat/conversations` | GET/POST | Conversations |
| `/api/v1/chat/conversations/{id}/messages` | POST | Send message |

## Project Structure

```
api-gateway/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   ├── dependencies/
│   │   ├── __init__.py
│   │   └── auth.py          # Authentication dependencies
│   ├── middleware/
│   │   ├── __init__.py
│   │   ├── request_id.py    # Request ID generation
│   │   └── logging.py       # Request logging
│   └── routers/
│       ├── __init__.py
│       ├── health.py        # Health endpoints
│       ├── auth.py          # Authentication routes
│       ├── repositories.py  # Repository routes
│       ├── search.py        # Search routes
│       └── chat.py          # Chat routes
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `SERVICE_HOST` | Host to bind | `0.0.0.0` |
| `SERVICE_PORT` | Port to bind | `8000` |
| `SERVICE_DEBUG` | Debug mode | `false` |
| `JWT_SECRET_KEY` | JWT signing key | Required |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | Access token TTL | `15` |
| `JWT_REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL | `7` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## Dependencies

- **FastAPI**: Web framework
- **SlowAPI**: Rate limiting
- **python-jose**: JWT handling
- **httpx**: HTTP client for service calls
- **redis**: Rate limit storage

## Running Locally

```bash
# Install dependencies
cd services/api-gateway
pip install -e ".[dev]"

# Run with uvicorn
uvicorn app.main:app --reload --port 8000

# Or with Python
python -m app.main
```

## Docker

```bash
# Build
docker build -t ai-search/api-gateway:latest .

# Run
docker run -p 8000:8000 --env-file .env ai-search/api-gateway:latest
```

## Authentication

### JWT Tokens

```bash
# Login to get tokens
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "password"}'

# Use access token
curl http://localhost:8000/api/v1/repositories \
  -H "Authorization: Bearer <access_token>"
```

### API Keys

```bash
# Create API key
curl -X POST http://localhost:8000/api/v1/auth/api-keys \
  -H "Authorization: Bearer <access_token>" \
  -d '{"name": "My Integration"}'

# Use API key
curl http://localhost:8000/api/v1/search \
  -H "X-API-Key: ask_live_xxx"
```

## Rate Limits

Default limits:
- **Search**: 60 requests/minute
- **Chat**: 30 requests/minute
- **Auth**: 10 requests/minute

## Testing

```bash
# Run tests
pytest tests/ -v

# With coverage
pytest tests/ --cov=app --cov-report=html
```

## API Documentation

Interactive API docs available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
