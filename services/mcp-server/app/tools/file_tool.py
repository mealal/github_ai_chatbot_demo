"""File tools for MCP server."""

from typing import Any

from bson import ObjectId

from common.config import get_settings
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


async def get_file_content(
    repository: str,
    file_path: str,
) -> dict[str, Any]:
    """Get content of a specific file.

    Args:
        repository: Repository name.
        file_path: Path to file.

    Returns:
        File content and metadata.
    """
    db = get_mongo_database()

    # Find repository
    repo = await db[settings.mongodb.repositories_collection].find_one(
        {"$or": [{"name": repository}, {"full_name": {"$regex": f"/{repository}$"}}]}
    )

    if not repo:
        return {"error": f"Repository '{repository}' not found"}

    repo_obj_id = repo["_id"]  # Keep as ObjectId for queries

    # Find file (repository_id stored as ObjectId in files collection)
    file_doc = await db[settings.mongodb.files_collection].find_one({
        "repository_id": repo_obj_id,
        "path": file_path,
    })

    if not file_doc:
        # Try partial match
        file_doc = await db[settings.mongodb.files_collection].find_one({
            "repository_id": repo_obj_id,
            "path": {"$regex": f"{file_path}$"},
        })

    if not file_doc:
        return {"error": f"File '{file_path}' not found in repository '{repository}'"}

    # Get all chunks for this file to reconstruct content (file_id stored as ObjectId)
    chunks = await db[settings.mongodb.code_chunks_collection].find({
        "file_id": file_doc["_id"],
    }).sort("start_line", 1).to_list(length=100)

    # Reconstruct content from chunks
    content = ""
    if chunks:
        # Merge chunks, handling overlaps
        lines: dict[int, str] = {}
        for chunk in chunks:
            chunk_lines = chunk.get("content", "").split("\n")
            start_line = chunk.get("start_line", 1)
            for i, line in enumerate(chunk_lines):
                line_num = start_line + i
                if line_num not in lines:
                    lines[line_num] = line

        if lines:
            max_line = max(lines.keys())
            content_lines = [lines.get(i, "") for i in range(1, max_line + 1)]
            content = "\n".join(content_lines)
    else:
        content = "[Content not available - file not yet processed]"

    return {
        "repository": repo.get("full_name", repository),
        "file_path": file_doc.get("path", file_path),
        "language": file_doc.get("language", "unknown"),
        "size_bytes": file_doc.get("size_bytes", 0),
        "line_count": file_doc.get("metadata", {}).get("line_count", 0),
        "content": content,
    }


async def list_repositories(
    language: str | None = None,
) -> dict[str, Any]:
    """List all indexed repositories.

    Args:
        language: Optional language filter.

    Returns:
        List of repositories.
    """
    db = get_mongo_database()

    query = {}
    if language:
        query["languages"] = language

    cursor = db[settings.mongodb.repositories_collection].find(
        query,
        {
            "_id": 0,
            "name": 1,
            "full_name": 1,
            "description": 1,
            "languages": 1,
            "stars": 1,
            "file_count": 1,
            "sync_status": 1,
        },
    ).sort("stars", -1)

    repos = await cursor.to_list(length=100)

    return {
        "total": len(repos),
        "repositories": [
            {
                "name": r.get("name", ""),
                "full_name": r.get("full_name", ""),
                "description": r.get("description", ""),
                "languages": r.get("languages", []),
                "stars": r.get("stars", 0),
                "file_count": r.get("file_count", 0),
                "sync_status": r.get("sync_status", "unknown"),
            }
            for r in repos
        ],
    }


async def get_file_by_chunk(chunk_id: str) -> dict[str, Any]:
    """Get file information from a chunk ID.

    Args:
        chunk_id: Chunk ID.

    Returns:
        File information.
    """
    db = get_mongo_database()

    # Find chunk
    chunk = await db[settings.mongodb.code_chunks_collection].find_one(
        {"_id": ObjectId(chunk_id)}
    )

    if not chunk:
        return {"error": "Chunk not found"}

    # Get file
    file_doc = await db[settings.mongodb.files_collection].find_one(
        {"_id": ObjectId(chunk["file_id"])}
    )

    if not file_doc:
        return {"error": "File not found"}

    # Get repository
    repo = await db[settings.mongodb.repositories_collection].find_one(
        {"_id": ObjectId(chunk["repository_id"])}
    )

    return {
        "file_path": file_doc.get("path", ""),
        "repository": repo.get("full_name", "") if repo else "",
        "language": file_doc.get("language", ""),
        "chunk_start_line": chunk.get("start_line", 0),
        "chunk_end_line": chunk.get("end_line", 0),
    }
