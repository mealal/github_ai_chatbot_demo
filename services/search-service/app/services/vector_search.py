"""Vector search service using MongoDB Atlas Vector Search."""

import time
from typing import Any

import httpx
from bson import ObjectId

from common.config import get_settings
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


class VectorSearchService:
    """Service for vector similarity search using MongoDB Atlas Vector Search."""

    def __init__(self) -> None:
        """Initialize vector search service."""
        self._index_name = settings.search.vector_index_name
        self._embedding_dimensions = settings.voyage.embedding_dimensions
        self._num_candidates_multiplier = settings.search.num_candidates_multiplier

    async def search(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        rerank: bool = True,
    ) -> dict[str, Any]:
        """Execute vector similarity search.

        Args:
            query: Search query string.
            filters: Optional filters (repositories, languages, etc.).
            limit: Maximum number of results.
            offset: Result offset for pagination.
            rerank: Whether to rerank results using Voyage AI.

        Returns:
            Search results dictionary.
        """
        start_time = time.perf_counter()
        db = get_mongo_database()

        # Get query embedding from embedding service
        query_embedding = await self._get_query_embedding(query)
        if not query_embedding:
            return self._empty_results(query, 0)

        # Build vector search pipeline
        pipeline = self._build_vector_search_pipeline(
            query_embedding, filters, limit + offset
        )

        # Execute search
        results = await db[settings.mongodb.code_chunks_collection].aggregate(
            pipeline
        ).to_list(length=limit + offset)

        # Apply offset
        results = results[offset:]

        # Get facets
        facets = await self._get_facets(db, filters)

        # Rerank if requested
        if rerank and results:
            results = await self._rerank_results(query, results)

        # Get repository names for results
        results = await self._enrich_results(db, results)

        search_time_ms = (time.perf_counter() - start_time) * 1000

        return {
            "query": query,
            "total_results": len(results),
            "search_time_ms": round(search_time_ms, 2),
            "results": [self._format_result(r) for r in results],
            "facets": facets,
        }

    def _build_vector_search_pipeline(
        self,
        query_embedding: list[float],
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Build MongoDB aggregation pipeline for vector search.

        Args:
            query_embedding: Query embedding vector.
            filters: Search filters.
            limit: Maximum results.

        Returns:
            Aggregation pipeline.
        """
        # Build filter for vector search
        vector_filter: dict[str, Any] = {}

        if filters:
            if filters.get("languages"):
                vector_filter["language"] = {"$in": filters["languages"]}

            if filters.get("chunk_types"):
                vector_filter["chunk_type"] = {"$in": filters["chunk_types"]}

            if filters.get("repositories"):
                # Need to convert repository names to IDs
                # For now, use repository_id if provided
                pass

        pipeline: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": self._index_name,
                    "path": "embedding",
                    "queryVector": query_embedding,
                    "numCandidates": limit * self._num_candidates_multiplier,
                    "limit": limit,
                }
            },
            {
                "$project": {
                    "_id": 1,
                    "content": 1,
                    "chunk_type": 1,
                    "name": 1,
                    "language": 1,
                    "start_line": 1,
                    "end_line": 1,
                    "file_id": 1,
                    "repository_id": 1,
                    "metadata": 1,
                    "score": {"$meta": "vectorSearchScore"},
                }
            },
        ]

        # Add filter if specified
        if vector_filter:
            pipeline[0]["$vectorSearch"]["filter"] = vector_filter

        return pipeline

    async def _get_query_embedding(self, query: str) -> list[float] | None:
        """Get embedding for search query.

        Args:
            query: Search query.

        Returns:
            Embedding vector or None if failed.
        """
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{settings.service.embedding_service_url}/embed/query",
                    json={"query": query},
                    timeout=30.0,
                )
                response.raise_for_status()
                return response.json()["embedding"]
        except Exception as e:
            logger.error("Failed to get query embedding", error=str(e))
            return None

    async def _rerank_results(
        self,
        query: str,
        results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Rerank search results using Voyage AI.

        Args:
            query: Search query.
            results: Search results to rerank.

        Returns:
            Reranked results.
        """
        try:
            documents = [r["content"] for r in results]

            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{settings.service.embedding_service_url}/rerank",
                    json={
                        "query": query,
                        "documents": documents,
                        "top_k": len(documents),
                    },
                    timeout=30.0,
                )
                response.raise_for_status()
                reranked = response.json()["results"]

                # Update results with rerank scores and reorder
                reranked_results = []
                for r in reranked:
                    result = results[r["index"]].copy()
                    result["rerank_score"] = r["score"]
                    reranked_results.append(result)

                return reranked_results

        except Exception as e:
            logger.warning("Reranking failed, returning original order", error=str(e))
            return results

    async def _get_facets(
        self,
        db: Any,
        filters: dict[str, Any] | None,
    ) -> dict[str, list[dict[str, Any]]]:
        """Get search result facets.

        Args:
            db: Database connection.
            filters: Current filters.

        Returns:
            Facet aggregations.
        """
        # Build match stage for current filters
        match_stage: dict[str, Any] = {"embedding": {"$exists": True}}

        if filters:
            if filters.get("languages"):
                match_stage["language"] = {"$in": filters["languages"]}
            if filters.get("chunk_types"):
                match_stage["chunk_type"] = {"$in": filters["chunk_types"]}

        # Language facets
        language_pipeline = [
            {"$match": {"embedding": {"$exists": True}}},
            {"$group": {"_id": "$language", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
        ]
        language_results = await db[settings.mongodb.code_chunks_collection].aggregate(
            language_pipeline
        ).to_list(length=10)

        # Chunk type facets
        type_pipeline = [
            {"$match": {"embedding": {"$exists": True}}},
            {"$group": {"_id": "$chunk_type", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 10},
        ]
        type_results = await db[settings.mongodb.code_chunks_collection].aggregate(
            type_pipeline
        ).to_list(length=10)

        return {
            "languages": [
                {"name": r["_id"], "count": r["count"]}
                for r in language_results if r["_id"]
            ],
            "repositories": [],  # Would need to join with repositories collection
            "chunk_types": [
                {"name": r["_id"], "count": r["count"]}
                for r in type_results if r["_id"]
            ],
        }

    async def _enrich_results(
        self,
        db: Any,
        results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Enrich results with repository and file information.

        Args:
            db: Database connection.
            results: Search results.

        Returns:
            Enriched results.
        """
        # Get unique repository IDs
        repo_ids = list(set(r.get("repository_id") for r in results if r.get("repository_id")))

        if not repo_ids:
            return results

        # Fetch repository names
        repos = {}
        cursor = db[settings.mongodb.repositories_collection].find(
            {"_id": {"$in": [ObjectId(rid) if isinstance(rid, str) else rid for rid in repo_ids]}},
            {"_id": 1, "full_name": 1},
        )
        async for doc in cursor:
            repos[str(doc["_id"])] = doc["full_name"]

        # Enrich results
        for result in results:
            repo_id = str(result.get("repository_id", ""))
            result["repository"] = repos.get(repo_id, "unknown")

        return results

    def _format_result(self, result: dict[str, Any]) -> dict[str, Any]:
        """Format a search result for API response.

        Args:
            result: Raw search result.

        Returns:
            Formatted result.
        """
        metadata = result.get("metadata", {})

        return {
            "chunk_id": str(result.get("_id", "")),
            "score": result.get("score", 0.0),
            "rerank_score": result.get("rerank_score"),
            "content": result.get("content", ""),
            "chunk_type": result.get("chunk_type", "unknown"),
            "name": result.get("name"),
            "file_path": metadata.get("file_path", ""),
            "repository": result.get("repository", "unknown"),
            "language": result.get("language", "unknown"),
            "start_line": result.get("start_line", 0),
            "end_line": result.get("end_line", 0),
            "context": None,  # Could fetch surrounding lines if needed
            "metadata": {
                "signature": metadata.get("signature"),
                "docstring": metadata.get("docstring"),
            },
        }

    def _empty_results(self, query: str, search_time_ms: float) -> dict[str, Any]:
        """Return empty results structure.

        Args:
            query: Search query.
            search_time_ms: Search time.

        Returns:
            Empty results dictionary.
        """
        return {
            "query": query,
            "total_results": 0,
            "search_time_ms": search_time_ms,
            "results": [],
            "facets": {
                "languages": [],
                "repositories": [],
                "chunk_types": [],
            },
        }

    async def get_index_status(self) -> dict[str, Any]:
        """Get vector search index status.

        Returns:
            Index status information.
        """
        db = get_mongo_database()

        # Get collection stats
        stats = await db.command("collStats", settings.mongodb.code_chunks_collection)

        # Count documents with embeddings
        with_embeddings = await db[settings.mongodb.code_chunks_collection].count_documents(
            {"embedding": {"$exists": True}}
        )
        total = await db[settings.mongodb.code_chunks_collection].count_documents({})

        return {
            "index_name": self._index_name,
            "total_documents": total,
            "indexed_documents": with_embeddings,
            "embedding_coverage": round(with_embeddings / max(total, 1) * 100, 2),
            "storage_size_mb": round(stats.get("storageSize", 0) / 1024 / 1024, 2),
        }
