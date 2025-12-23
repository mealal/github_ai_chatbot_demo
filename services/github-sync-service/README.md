# GitHub Sync Service

Handles repository discovery and synchronization from GitHub. Fetches repository metadata and file contents for indexing.

## Overview

The GitHub Sync Service:

- **Discovers Repositories**: Scans GitHub organizations for repositories
- **Syncs File Content**: Downloads and processes repository files
- **Tracks Progress**: Maintains sync job status and progress
- **Manages Rate Limits**: Respects GitHub API rate limits
- **Handles Incremental Updates**: Only syncs changed files

## Port

- **Default**: 8001

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/discover` | POST | Discover repositories in organization |
| `/sync` | POST | Start repository sync |
| `/sync/{job_id}/status` | GET | Get sync job status |
| `/rate-limit` | GET | Get GitHub API rate limit status |

## Project Structure

```
github-sync-service/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application
│   └── services/
│       ├── __init__.py
│       ├── github_client.py  # GitHub API client
│       └── sync_manager.py   # Sync job orchestration
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `GITHUB_TOKEN` | GitHub Personal Access Token | Required |
| `GITHUB_ORG_NAME` | Organization to discover from | `epicgames` |
| `GITHUB_API_BASE_URL` | GitHub API URL | `https://api.github.com` |
| `GITHUB_RATE_LIMIT_BUFFER` | Buffer before hitting limit | `100` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

### GitHub Enterprise

For GitHub Enterprise:

```bash
GITHUB_API_BASE_URL=https://github.mycompany.com/api/v3
GITHUB_ORG_NAME=my-organization
```

## Sync Process

1. **Job Creation**: API Gateway creates a sync job record
2. **File Discovery**: GitHub client lists all files in repository
3. **Content Fetching**: Downloads file content in batches
4. **Code Processing**: Sends files to Code Processor Service
5. **Progress Updates**: Updates job progress in MongoDB
6. **Completion**: Marks job as completed or failed

### Sync Job States

| Status | Description |
|--------|-------------|
| `not_synced` | Initial state, never synced |
| `pending` | Job created, waiting to start |
| `running` | Sync in progress |
| `completed` | Successfully finished |
| `failed` | Sync failed with error |

### Stale Job Cleanup

Jobs stuck in `pending` or `running` for more than 30 minutes are automatically cleaned up to prevent blocking new syncs.

## Rate Limiting

The service tracks GitHub API rate limits and:
- Pauses when approaching limits
- Maintains a configurable buffer
- Logs remaining requests

Check rate limit status:

```bash
curl http://localhost:8001/rate-limit
```

Response:
```json
{
  "remaining": 4850,
  "limit": 5000,
  "reset_at": "2024-01-15T10:30:00Z"
}
```

## Running Locally

```bash
# Install dependencies
cd services/github-sync-service
pip install -e ".[dev]"

# Run with uvicorn
uvicorn app.main:app --reload --port 8001
```

## Docker

```bash
# Build
docker build -t ai-search/github-sync-service:latest .

# Run
docker run -p 8001:8001 --env-file .env ai-search/github-sync-service:latest
```

## API Examples

### Discover Repositories

```bash
curl -X POST http://localhost:8001/discover \
  -H "Content-Type: application/json" \
  -d '{"force_refresh": false}'
```

Response:
```json
{
  "status": "success",
  "repositories_found": 15,
  "repositories": [
    {
      "name": "UnrealEngine",
      "full_name": "EpicGames/UnrealEngine",
      "stars": 12500,
      "language": "C++"
    }
  ]
}
```

### Start Sync

```bash
curl -X POST http://localhost:8001/sync \
  -H "Content-Type: application/json" \
  -d '{"job_id": "...", "repository_id": "..."}'
```

### Check Status

```bash
curl http://localhost:8001/sync/JOB_ID/status
```

Response:
```json
{
  "job_id": "...",
  "status": "running",
  "progress": {
    "total_files": 1000,
    "processed_files": 450,
    "percentage": 45.0
  }
}
```

## File Filtering

The service filters files based on:

- **Extensions**: Only supported code files (`.py`, `.js`, `.ts`, `.cpp`, etc.)
- **Size**: Files under 500KB
- **Paths**: Excludes `node_modules`, `.git`, `vendor`, etc.

## Testing

```bash
# Run tests
pytest tests/ -v

# With coverage
pytest tests/ --cov=app --cov-report=html
```

## Troubleshooting

### Sync Stuck at 0%

1. Check GitHub token is valid
2. Verify repository exists and is accessible
3. Check service logs for errors

### "Sync Already Pending" Error

Stale jobs are automatically cleaned up after 30 minutes. If issue persists, check MongoDB for stuck jobs.

### Rate Limit Exceeded

Wait for rate limit reset or use a token with higher limits.
