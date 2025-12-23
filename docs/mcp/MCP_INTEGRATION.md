# MCP Integration Guide

Complete guide for integrating AI Search with Model Context Protocol (MCP) clients.

## Overview

AI Search includes an MCP server that exposes code search capabilities as tools, resources, and prompts that can be used by AI assistants like Claude Desktop.

The MCP server provides:
- **Tools**: Executable functions for searching and retrieving code
- **Resources**: Direct access to repositories and files
- **Prompts**: Pre-built prompt templates for common tasks

## Table of Contents

1. [Quick Start](#quick-start)
2. [Available Tools](#available-tools)
3. [Available Resources](#available-resources)
4. [Available Prompts](#available-prompts)
5. [Client Configuration](#client-configuration)
6. [Usage Examples](#usage-examples)
7. [API Reference](#api-reference)

---

## Quick Start

### 1. Start the MCP Server

```bash
# With Docker Compose
docker-compose up -d mcp-server

# Or standalone
cd services/mcp-server
uvicorn app.main:app --port 8006
```

### 2. Verify Server is Running

```bash
curl http://localhost:8006/mcp/info
```

Response:
```json
{
  "name": "epicgames-code-search",
  "version": "0.1.0",
  "tools": ["search_code", "get_file_content", "list_repositories", "get_function_signature"],
  "resources": ["repository://{repo_name}", "file://{repo_name}/{file_path}"],
  "prompts": ["explain_code", "find_similar_code"]
}
```

### 3. Configure Your MCP Client

See [Client Configuration](#client-configuration) below.

---

## Available Tools

### search_code

Search for code across indexed repositories using semantic and keyword search.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `query` | string | Yes | Natural language or code query |
| `repositories` | string[] | No | Filter by repository names |
| `languages` | string[] | No | Filter by programming languages |
| `limit` | integer | No | Max results (default: 10, max: 50) |

**Example Request**

```json
{
  "tool": "search_code",
  "arguments": {
    "query": "authentication middleware JWT validation",
    "languages": ["python", "typescript"],
    "limit": 5
  }
}
```

**Example Response**

```json
{
  "total_results": 42,
  "results": [
    {
      "file_path": "src/middleware/auth.py",
      "repository": "EpicGames/UnrealEngine",
      "language": "python",
      "name": "validate_jwt_token",
      "chunk_type": "function",
      "start_line": 45,
      "end_line": 78,
      "content": "def validate_jwt_token(token: str) -> dict:\n    \"\"\"Validate JWT token and return payload.\"\"\"\n    ...",
      "score": 0.95
    }
  ]
}
```

---

### get_file_content

Retrieve the full content of a specific file from an indexed repository.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `repository` | string | Yes | Repository name (e.g., "UnrealEngine") |
| `file_path` | string | Yes | Path to file within repository |

**Example Request**

```json
{
  "tool": "get_file_content",
  "arguments": {
    "repository": "UnrealEngine",
    "file_path": "src/middleware/auth.py"
  }
}
```

**Example Response**

```json
{
  "repository": "EpicGames/UnrealEngine",
  "file_path": "src/middleware/auth.py",
  "language": "python",
  "size_bytes": 4521,
  "line_count": 156,
  "content": "\"\"\"Authentication middleware.\"\"\"\n\nimport jwt\n..."
}
```

---

### list_repositories

List all indexed repositories with optional language filter.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `language` | string | No | Filter by programming language |

**Example Request**

```json
{
  "tool": "list_repositories",
  "arguments": {
    "language": "cpp"
  }
}
```

**Example Response**

```json
{
  "total": 15,
  "repositories": [
    {
      "name": "UnrealEngine",
      "full_name": "EpicGames/UnrealEngine",
      "description": "Unreal Engine source code",
      "languages": ["C++", "C#", "Python"],
      "stars": 12500,
      "file_count": 45000,
      "sync_status": "completed"
    }
  ]
}
```

---

### get_function_signature

Find function and method signatures matching a pattern.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `pattern` | string | Yes | Function name pattern to search |
| `repository` | string | No | Filter by repository |

**Example Request**

```json
{
  "tool": "get_function_signature",
  "arguments": {
    "pattern": "authenticate",
    "repository": "UnrealEngine"
  }
}
```

**Example Response**

```json
{
  "pattern": "authenticate",
  "total_matches": 8,
  "functions": [
    {
      "name": "authenticate_user",
      "signature": "def authenticate_user(username: str, password: str) -> Optional[User]",
      "file_path": "src/auth/user_auth.py",
      "repository": "EpicGames/UnrealEngine",
      "language": "python",
      "start_line": 45,
      "docstring": "Authenticate a user with username and password."
    }
  ]
}
```

---

## Available Resources

### repository://{repo_name}

Access repository information and statistics.

**URI Format**: `repository://UnrealEngine`

**Returns**: JSON with repository metadata

```json
{
  "name": "UnrealEngine",
  "full_name": "EpicGames/UnrealEngine",
  "description": "Unreal Engine source code",
  "languages": ["C++", "C#"],
  "stars": 12500,
  "file_count": 45000,
  "last_sync": "2024-01-15T10:30:00Z"
}
```

---

### file://{repo_name}/{file_path}

Access file content directly.

**URI Format**: `file://UnrealEngine/src/main.cpp`

**Returns**: Raw file content as text

---

## Available Prompts

### explain_code

Generate a prompt to explain a code snippet.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `code` | string | Yes | Code to explain |
| `context` | string | No | Additional context |

**Example**

```json
{
  "prompt": "explain_code",
  "arguments": {
    "code": "def validate_token(token):\n    return jwt.decode(token, SECRET_KEY)",
    "context": "This is from the authentication module"
  }
}
```

**Generated Prompt**

```
Please explain the following code:

```
def validate_token(token):
    return jwt.decode(token, SECRET_KEY)
```

Additional context: This is from the authentication module
```

---

### find_similar_code

Generate a prompt to find similar code implementations.

**Parameters**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `description` | string | Yes | What the code should do |

**Example**

```json
{
  "prompt": "find_similar_code",
  "arguments": {
    "description": "handles HTTP request authentication using JWT tokens"
  }
}
```

**Generated Prompt**

```
Search for code implementations that: handles HTTP request authentication using JWT tokens
```

---

## Client Configuration

### Claude Desktop

Add to `claude_desktop_config.json`:

**Location**:
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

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

Or using curl directly:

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

### Custom MCP Client

Connect via Server-Sent Events (SSE):

```typescript
const eventSource = new EventSource('http://localhost:8006/mcp');

eventSource.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log('MCP message:', message);
};

// Send tool call
async function callTool(tool: string, args: object) {
  const response = await fetch('http://localhost:8006/mcp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      type: 'tool_call',
      tool,
      arguments: args
    })
  });
  return response.json();
}
```

### Python Client

```python
import httpx
import json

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

    async def search_code(self, query: str, **kwargs) -> dict:
        return await self.call_tool("search_code", {"query": query, **kwargs})

# Usage
client = MCPClient()
results = await client.search_code("authentication handler", languages=["python"])
```

---

## Usage Examples

### Example 1: Find Authentication Code

**User Query**: "Find how authentication is implemented"

**Claude uses search_code tool**:
```json
{
  "tool": "search_code",
  "arguments": {
    "query": "authentication implementation login middleware",
    "limit": 10
  }
}
```

**Claude Response**:
> I found several authentication implementations in the codebase. The main authentication logic is in `src/middleware/auth.py`. Here's how it works...

---

### Example 2: Get Specific File

**User Query**: "Show me the auth.py file"

**Claude uses get_file_content tool**:
```json
{
  "tool": "get_file_content",
  "arguments": {
    "repository": "UnrealEngine",
    "file_path": "src/middleware/auth.py"
  }
}
```

---

### Example 3: List Available Repositories

**User Query**: "What repositories have Python code?"

**Claude uses list_repositories tool**:
```json
{
  "tool": "list_repositories",
  "arguments": {
    "language": "python"
  }
}
```

---

### Example 4: Find Function Signatures

**User Query**: "Find all validate functions"

**Claude uses get_function_signature tool**:
```json
{
  "tool": "get_function_signature",
  "arguments": {
    "pattern": "validate"
  }
}
```

---

## API Reference

### Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check |
| `/mcp/info` | GET | Server capabilities |
| `/mcp` | GET (SSE) | MCP event stream |
| `/mcp` | POST | Tool/resource calls |

### Health Check

```bash
curl http://localhost:8006/health
```

```json
{"status": "healthy", "service": "mcp-server"}
```

### Server Info

```bash
curl http://localhost:8006/mcp/info
```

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

### Resource Access

```bash
curl -X POST http://localhost:8006/mcp \
  -H "Content-Type: application/json" \
  -d '{
    "type": "resource_read",
    "uri": "repository://UnrealEngine"
  }'
```

---

## Troubleshooting

### Connection Refused

```
Error: connect ECONNREFUSED 127.0.0.1:8006
```

**Solution**: Ensure MCP server is running:
```bash
docker-compose ps mcp-server
# Or check logs
docker-compose logs mcp-server
```

### Tool Returns Empty Results

**Possible causes**:
1. No repositories synced - Run repository sync first
2. Search service not running - Check search-service health
3. MongoDB connection issue - Verify MONGODB_URI

### Claude Desktop Not Connecting

1. Verify config file location is correct
2. Restart Claude Desktop after config changes
3. Check MCP server is accessible from host network
4. Review Claude Desktop logs for errors

### SSE Connection Drops

For long-running connections, ensure:
- No proxy timeouts
- Keep-alive headers enabled
- Proper error reconnection handling in client
