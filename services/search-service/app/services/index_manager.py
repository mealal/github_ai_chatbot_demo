"""MongoDB Atlas index management for search service."""

from typing import Any

from pymongo.errors import OperationFailure

from common.config import get_settings
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


# Vector Search Index Definition
VECTOR_INDEX_DEFINITION = {
    "name": settings.search.vector_index_name,
    "type": "vectorSearch",
    "definition": {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": settings.voyage.embedding_dimensions,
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
}

# Atlas Search Index Definition
SEARCH_INDEX_DEFINITION = {
    "name": settings.search.search_index_name,
    "type": "search",
    "definition": {
        "mappings": {
            "dynamic": False,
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
}


class IndexManager:
    """Manages MongoDB Atlas search indexes."""

    def __init__(self) -> None:
        """Initialize index manager."""
        self._db = get_mongo_database()
        self._collection = self._db[settings.mongodb.code_chunks_collection]
        self._atlas_search_available = True
        self._vector_search_available = True

    async def ensure_indexes(self) -> dict[str, Any]:
        """Ensure all required indexes exist.

        Returns:
            Status of index creation.
        """
        result = {
            "vector_index": None,
            "search_index": None,
            "regular_indexes": [],
        }

        # Create Atlas Search indexes (vector + full-text)
        try:
            await self._ensure_atlas_indexes(result)
        except Exception as e:
            logger.error("Atlas Search indexes creation failed", error=str(e))
            self._atlas_search_available = False

        # Create regular indexes for filtering
        await self._ensure_regular_indexes(result)

        return result

    async def _ensure_atlas_indexes(self, result: dict[str, Any]) -> None:
        """Ensure Atlas Search indexes exist.

        Args:
            result: Result dict to update.
        """
        # Get existing search indexes
        existing_indexes = set()
        try:
            cursor = self._collection.list_search_indexes()
            async for idx in cursor:
                existing_indexes.add(idx["name"])
                logger.debug("Found search index", name=idx["name"], status=idx.get("status"))
        except OperationFailure as e:
            if "not supported" in str(e).lower() or "command" in str(e).lower():
                self._atlas_search_available = False
                raise
            raise

        # Create Vector Search Index
        if VECTOR_INDEX_DEFINITION["name"] not in existing_indexes:
            try:
                await self._collection.create_search_index(VECTOR_INDEX_DEFINITION)
                result["vector_index"] = "created"
                logger.info("Created vector search index", name=VECTOR_INDEX_DEFINITION["name"])
            except OperationFailure as e:
                result["vector_index"] = f"error: {e}"
                logger.error("Failed to create vector index", error=str(e))
        else:
            result["vector_index"] = "exists"

        # Create Atlas Search Index
        if SEARCH_INDEX_DEFINITION["name"] not in existing_indexes:
            try:
                await self._collection.create_search_index(SEARCH_INDEX_DEFINITION)
                result["search_index"] = "created"
                logger.info("Created search index", name=SEARCH_INDEX_DEFINITION["name"])
            except OperationFailure as e:
                result["search_index"] = f"error: {e}"
                logger.error("Failed to create search index", error=str(e))
        else:
            result["search_index"] = "exists"

    async def _ensure_regular_indexes(self, result: dict[str, Any]) -> None:
        """Ensure regular indexes exist for filtering.

        Args:
            result: Result dict to update.
        """
        indexes = [
            ({"language": 1}, "language_idx"),
            ({"chunk_type": 1}, "chunk_type_idx"),
            ({"repository_id": 1}, "repository_id_idx"),
            ({"file_id": 1}, "file_id_idx"),
        ]

        existing = await self._collection.index_information()

        for keys, name in indexes:
            if name in existing:
                result["regular_indexes"].append({"name": name, "status": "exists"})
            else:
                try:
                    await self._collection.create_index(list(keys.items()), name=name)
                    result["regular_indexes"].append({"name": name, "status": "created"})
                except OperationFailure as e:
                    result["regular_indexes"].append({"name": name, "status": f"error: {e}"})

    async def get_index_status(self) -> dict[str, Any]:
        """Get status of all search indexes.

        Returns:
            Index status information.
        """
        status = {
            "atlas_search_available": self._atlas_search_available,
            "vector_search_available": self._vector_search_available,
            "search_indexes": [],
            "regular_indexes": [],
        }

        # Get search indexes
        if self._atlas_search_available:
            try:
                cursor = self._collection.list_search_indexes()
                async for idx in cursor:
                    status["search_indexes"].append({
                        "name": idx["name"],
                        "type": idx.get("type", "unknown"),
                        "status": idx.get("status", "unknown"),
                    })
            except Exception as e:
                status["search_indexes_error"] = str(e)

        # Get regular indexes
        try:
            existing = await self._collection.index_information()
            for name, info in existing.items():
                if name != "_id_":
                    status["regular_indexes"].append({
                        "name": name,
                        "keys": info.get("key"),
                    })
        except Exception as e:
            status["regular_indexes_error"] = str(e)

        return status

    async def drop_search_indexes(self) -> dict[str, Any]:
        """Drop all search indexes (for cleanup/reset).

        Returns:
            Deletion results.
        """
        result = {"dropped": [], "errors": []}

        try:
            cursor = self._collection.list_search_indexes()
            async for idx in cursor:
                try:
                    await self._collection.drop_search_index(idx["name"])
                    result["dropped"].append(idx["name"])
                    logger.info("Dropped search index", name=idx["name"])
                except OperationFailure as e:
                    result["errors"].append({"name": idx["name"], "error": str(e)})
        except Exception as e:
            result["errors"].append({"error": str(e)})

        return result
