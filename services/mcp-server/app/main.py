"""MCP Server main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Any

from fastapi import FastAPI
from mcp.server import Server
from mcp.server.fastmcp import FastMCP

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.tools.search_tool import search_code, get_function_signature
from app.tools.file_tool import get_file_content, list_repositories

settings = get_settings()
logger = get_logger(__name__)

# Initialize MCP server
mcp = FastMCP("epicgames-code-search")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    # Startup
    setup_logging(
        service_name="mcp-server",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting MCP Server", port=8006)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    yield

    # Shutdown
    logger.info("Shutting down MCP Server")
    await MongoDBConnection.close()
    await RedisConnection.close()


# Create FastAPI app
app = FastAPI(
    title="MCP Server",
    description="Model Context Protocol server for Epic Games code search",
    version="0.1.0",
    lifespan=lifespan,
)


# Register MCP tools
@mcp.tool()
async def search_code_tool(
    query: str,
    repositories: list[str] | None = None,
    languages: list[str] | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search for code across Epic Games repositories.

    Args:
        query: Natural language or code query to search for.
        repositories: Optional list of repository names to filter by.
        languages: Optional list of programming languages to filter by.
        limit: Maximum number of results to return (default: 10).

    Returns:
        Search results with code snippets and metadata.
    """
    return await search_code(
        query=query,
        repositories=repositories or [],
        languages=languages or [],
        limit=limit,
    )


@mcp.tool()
async def get_file_content_tool(
    repository: str,
    file_path: str,
) -> dict[str, Any]:
    """Retrieve the full content of a specific file.

    Args:
        repository: Repository name (e.g., "UnrealEngine").
        file_path: Path to the file within the repository.

    Returns:
        File content and metadata.
    """
    return await get_file_content(
        repository=repository,
        file_path=file_path,
    )


@mcp.tool()
async def list_repositories_tool(
    language: str | None = None,
) -> dict[str, Any]:
    """List all indexed Epic Games repositories.

    Args:
        language: Optional filter by primary programming language.

    Returns:
        List of repositories with basic information.
    """
    return await list_repositories(language=language)


@mcp.tool()
async def get_function_signature_tool(
    pattern: str,
    repository: str | None = None,
) -> dict[str, Any]:
    """Get function/method signatures matching a pattern.

    Args:
        pattern: Function name pattern to search for.
        repository: Optional repository to filter by.

    Returns:
        List of matching function signatures.
    """
    return await get_function_signature(
        pattern=pattern,
        repository=repository,
    )


# Register MCP resources
@mcp.resource("repository://{repo_name}")
async def get_repository_resource(repo_name: str) -> str:
    """Get repository information and statistics.

    Args:
        repo_name: Repository name.

    Returns:
        Repository information as JSON string.
    """
    import json
    from common.utils.database import get_mongo_database

    db = get_mongo_database()
    repo = await db[settings.mongodb.repositories_collection].find_one(
        {"name": repo_name}
    )

    if not repo:
        return json.dumps({"error": f"Repository '{repo_name}' not found"})

    return json.dumps({
        "name": repo.get("name"),
        "full_name": repo.get("full_name"),
        "description": repo.get("description"),
        "languages": repo.get("languages", []),
        "stars": repo.get("stars", 0),
        "file_count": repo.get("file_count", 0),
        "last_sync": repo.get("last_sync_at", "").isoformat() if repo.get("last_sync_at") else None,
    })


@mcp.resource("file://{repo_name}/{file_path}")
async def get_file_resource(repo_name: str, file_path: str) -> str:
    """Get file content.

    Args:
        repo_name: Repository name.
        file_path: Path to file.

    Returns:
        File content.
    """
    result = await get_file_content(
        repository=repo_name,
        file_path=file_path,
    )

    if result.get("error"):
        return f"Error: {result['error']}"

    return result.get("content", "")


# Register MCP prompts
@mcp.prompt()
def explain_code_prompt(code: str, context: str = "") -> str:
    """Generate a prompt to explain a code snippet.

    Args:
        code: Code to explain.
        context: Optional additional context.

    Returns:
        Explanation prompt.
    """
    prompt = f"Please explain the following code:\n\n```\n{code}\n```"
    if context:
        prompt += f"\n\nAdditional context: {context}"
    return prompt


@mcp.prompt()
def find_similar_code_prompt(description: str) -> str:
    """Generate a prompt to find similar code implementations.

    Args:
        description: Description of what the code should do.

    Returns:
        Search prompt.
    """
    return f"Search for code implementations that: {description}"


# Health check endpoint
@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "mcp-server"}


# MCP endpoint info
@app.get("/mcp/info")
async def mcp_info() -> dict:
    """Get MCP server information."""
    return {
        "name": "epicgames-code-search",
        "version": "0.1.0",
        "description": "MCP server for searching Epic Games code repositories",
        "tools": [
            "search_code",
            "get_file_content",
            "list_repositories",
            "get_function_signature",
        ],
        "resources": [
            "repository://{repo_name}",
            "file://{repo_name}/{file_path}",
        ],
        "prompts": [
            "explain_code",
            "find_similar_code",
        ],
    }


# Mount MCP server using SSE transport
app.mount("/mcp", mcp.sse_app())


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8006,
        reload=settings.service.debug,
    )
