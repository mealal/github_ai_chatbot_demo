"""Search tools for MCP server."""

from typing import Any

import httpx

from common.config import get_settings
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


async def search_code(
    query: str,
    repositories: list[str],
    languages: list[str],
    limit: int = 10,
) -> dict[str, Any]:
    """Search for code across repositories.

    Args:
        query: Search query.
        repositories: Repository filter.
        languages: Language filter.
        limit: Maximum results.

    Returns:
        Search results.
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.service.search_service_url}/search",
                json={
                    "query": query,
                    "search_type": "hybrid",
                    "filters": {
                        "repositories": repositories,
                        "languages": languages,
                    },
                    "limit": limit,
                    "rerank": True,
                },
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()

            # Format results for MCP
            return {
                "total_results": data.get("total_results", 0),
                "results": [
                    {
                        "file_path": r.get("file_path", ""),
                        "repository": r.get("repository", ""),
                        "language": r.get("language", ""),
                        "name": r.get("name"),
                        "chunk_type": r.get("chunk_type", ""),
                        "start_line": r.get("start_line", 0),
                        "end_line": r.get("end_line", 0),
                        "content": r.get("content", ""),
                        "score": r.get("score", 0.0),
                    }
                    for r in data.get("results", [])
                ],
            }

    except httpx.RequestError as e:
        logger.error("Search request failed", error=str(e))
        return {"error": f"Search failed: {str(e)}", "results": []}
    except httpx.HTTPStatusError as e:
        logger.error("Search error", status_code=e.response.status_code)
        return {"error": f"Search error: {e.response.status_code}", "results": []}


async def get_function_signature(
    pattern: str,
    repository: str | None = None,
) -> dict[str, Any]:
    """Search for function signatures matching a pattern.

    Args:
        pattern: Function name pattern.
        repository: Optional repository filter.

    Returns:
        Matching function signatures.
    """
    # Build search query
    query = f"function {pattern}"

    filters = {"chunk_types": ["function"]}
    if repository:
        filters["repositories"] = [repository]

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.service.search_service_url}/search",
                json={
                    "query": query,
                    "search_type": "hybrid",
                    "filters": filters,
                    "limit": 20,
                    "rerank": True,
                },
                timeout=30.0,
            )
            response.raise_for_status()
            data = response.json()

            # Extract function signatures
            functions = []
            for r in data.get("results", []):
                metadata = r.get("metadata", {})
                signature = metadata.get("signature")

                if signature or r.get("name"):
                    functions.append({
                        "name": r.get("name", ""),
                        "signature": signature or "",
                        "file_path": r.get("file_path", ""),
                        "repository": r.get("repository", ""),
                        "language": r.get("language", ""),
                        "start_line": r.get("start_line", 0),
                        "docstring": metadata.get("docstring", ""),
                    })

            return {
                "pattern": pattern,
                "total_matches": len(functions),
                "functions": functions,
            }

    except Exception as e:
        logger.error("Function search failed", error=str(e))
        return {"error": str(e), "functions": []}
