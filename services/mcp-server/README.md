# MCP Server

Model Context Protocol (MCP) server that exposes AI Search capabilities to MCP-compatible clients like Claude Desktop.

## Overview

The MCP Server provides:

- **Tools**: Searchable code functions for AI assistants
- **Resources**: Direct access to repositories and files
- **Prompts**: Pre-built templates for common tasks
- **SSE Transport**: Real-time communication via Server-Sent Events

## Port

- **Default**: 8006

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/mcp/info` | GET | Server capabilities |
| `/mcp` | GET (SSE) | MCP event stream |
| `/mcp` | POST | Tool/resource calls |

## Project Structure

```
mcp-server/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI application + MCP setup
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── search_tool.py    # search_code, get_function_signature
│   │   └── file_tool.py      # get_file_content, list_repositories
│   ├── resources/
│   │   └── __init__.py       # Resource handlers
│   └── prompts/
│       └── __init__.py       # Prompt templates
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Available Tools

### search_code

Search for code across indexed repositories.

```json
{
  "tool": "search_code",
  "arguments": {
    "query": "authentication middleware",
    "repositories": ["UnrealEngine"],
    "languages": ["python"],
    "limit": 10
  }
}
```

### get_file_content

Retrieve full file content.

```json
{
  "tool": "get_file_content",
  "arguments": {
    "repository": "UnrealEngine",
    "file_path": "src/auth.py"
  }
}
```

### list_repositories

List all indexed repositories.

```json
{
  "tool": "list_repositories",
  "arguments": {
    "language": "python"
  }
}
```

### get_function_signature

Find function signatures matching a pattern.

```json
{
  "tool": "get_function_signature",
  "arguments": {
    "pattern": "authenticate",
    "repository": "UnrealEngine"
  }
}
```

## Available Resources

| URI Pattern | Description |
|-------------|-------------|
| `repository://{name}` | Repository metadata |
| `file://{repo}/{path}` | File content |

## Available Prompts

| Prompt | Description |
|--------|-------------|
| `explain_code` | Explain a code snippet |
| `find_similar_code` | Find similar implementations |

## Configuration

Environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `SERVICE_HOST` | Host to bind | `0.0.0.0` |
| `SERVICE_PORT` | Port to bind | `8006` |
| `SERVICE_SEARCH_URL` | Search service URL | `http://search-service:8004` |
| `MONGODB_URI` | MongoDB connection | Required |
| `REDIS_URL` | Redis URL | Required |

## Running Locally

```bash
# Install dependencies
cd services/mcp-server
pip install -e ".[dev]"

# Run with uvicorn
uvicorn app.main:app --reload --port 8006
```

## Docker

```bash
# Build
docker build -t ai-search/mcp-server:latest .

# Run
docker run -p 8006:8006 --env-file .env ai-search/mcp-server:latest
```

## Client Configuration

### Claude Desktop

Add to `claude_desktop_config.json`:

**macOS**: `~/Library/Application Support/Claude/claude_desktop_config.json`
**Windows**: `%APPDATA%\Claude\claude_desktop_config.json`
**Linux**: `~/.config/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "ai-search": {
      "command": "npx",
      "args": [
        "-y",
        "@anthropic/mcp-proxy",
        "http://localhost:8006/mcp"
      ]
    }
  }
}
```

### Direct Connection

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

## API Examples

### Server Info

```bash
curl http://localhost:8006/mcp/info
```

Response:
```json
{
  "name": "epicgames-code-search",
  "version": "0.1.0",
  "description": "MCP server for searching Epic Games code repositories",
  "tools": ["search_code", "get_file_content", "list_repositories", "get_function_signature"],
  "resources": ["repository://{repo_name}", "file://{repo_name}/{file_path}"],
  "prompts": ["explain_code", "find_similar_code"]
}
```

### Tool Call

```bash
curl -X POST http://localhost:8006/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "type": "tool_call",
    "tool": "search_code",
    "arguments": {
      "query": "authentication",
      "limit": 5
    }
  }'
```

### Resource Read

```bash
curl -X POST http://localhost:8006/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "type": "resource_read",
    "uri": "repository://UnrealEngine"
  }'
```

## SSE Transport

Connect to `/mcp` via GET for Server-Sent Events:

```javascript
const eventSource = new EventSource('http://localhost:8006/mcp');

eventSource.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log('MCP message:', message);
};
```

## Python Client

```python
import httpx

class MCPClient:
    def __init__(self, base_url: str = "http://localhost:8006"):
        self.base_url = base_url

    async def call_tool(self, tool: str, arguments: dict) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/mcp",
                json={
                    "type": "tool_call",
                    "tool": tool,
                    "arguments": arguments
                }
            )
            return response.json()

# Usage
client = MCPClient()
results = await client.call_tool("search_code", {"query": "auth"})
```

## Testing

```bash
# Run tests
pytest tests/ -v

# Test MCP protocol
pytest tests/test_mcp.py -v
```

## Troubleshooting

### Connection Refused

Ensure MCP server is running:
```bash
curl http://localhost:8006/health
```

### Claude Desktop Not Connecting

1. Verify config file location
2. Restart Claude Desktop after changes
3. Check MCP server logs

### Empty Tool Results

1. Verify repositories are synced
2. Check search service connectivity
3. Test search directly

## Adding New Tools

1. Create tool function in `app/tools/`:

```python
# app/tools/my_tool.py
async def my_tool(param: str) -> dict:
    """Tool description."""
    return {"result": param}
```

2. Register in `app/main.py`:

```python
from app.tools.my_tool import my_tool

@mcp.tool()
async def my_tool_handler(param: str) -> dict:
    """Tool description for MCP."""
    return await my_tool(param)
```

## Security

- MCP server should only be accessible from trusted clients
- Consider adding authentication for production use
- Use network policies to restrict access in Kubernetes
