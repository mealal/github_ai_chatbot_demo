"""Hybrid search service using MongoDB Atlas $rankFusion.

This implementation uses MongoDB 8.0+ $rankFusion operator to combine
$vectorSearch (semantic) and $search (full-text) results using
Reciprocal Rank Fusion (RRF) algorithm.

Reference: https://www.mongodb.com/docs/atlas/atlas-vector-search/hybrid-search/
"""

import time
from typing import Any

from common.config import get_settings
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

from app.services.vector_search import VectorSearchService

settings = get_settings()
logger = get_logger(__name__)


class HybridSearchService:
    """Service for hybrid search using MongoDB Atlas $rankFusion.

    Combines vector search (semantic) and full-text search using
    Reciprocal Rank Fusion for optimal result ranking.
    """

    def __init__(self, vector_search: VectorSearchService) -> None:
        """Initialize hybrid search service.

        Args:
            vector_search: Vector search service instance for embeddings.
        """
        self._vector_search = vector_search
        # Use configured index names and weights
        self._vector_index_name = settings.search.vector_index_name
        self._search_index_name = settings.search.search_index_name
        # RRF weights: higher weight = more influence on final ranking
        self._vector_weight = settings.search.vector_weight
        self._text_weight = settings.search.text_weight
        self._num_candidates_multiplier = settings.search.num_candidates_multiplier

    async def search(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        rerank: bool = True,
    ) -> dict[str, Any]:
        """Execute hybrid search using $rankFusion.

        Combines semantic vector search with full-text search using
        MongoDB Atlas $rankFusion operator with RRF algorithm.

        Args:
            query: Search query string.
            filters: Optional filters (languages, chunk_types, etc.).
            limit: Maximum results to return.
            offset: Result offset for pagination.
            rerank: Whether to rerank results using Voyage AI.

        Returns:
            Search results with combined ranking.
        """
        start_time = time.perf_counter()
        db = get_mongo_database()

        # Get query embedding for vector search
        query_embedding = await self._vector_search._get_query_embedding(query)
        if not query_embedding:
            logger.warning("Failed to get query embedding, falling back to text-only search")
            return await self._text_only_search(query, filters, limit, offset)

        # Build and execute hybrid search pipeline
        pipeline = self._build_hybrid_pipeline(
            query=query,
            query_embedding=query_embedding,
            filters=filters,
            limit=limit + offset,
        )

        try:
            results = await db[settings.mongodb.code_chunks_collection].aggregate(
                pipeline
            ).to_list(length=limit + offset)

            logger.info(
                "Hybrid search completed",
                query=query[:50],
                result_count=len(results),
            )

        except Exception as e:
            # If $rankFusion fails (e.g., missing search index), fall back to manual fusion
            logger.warning(
                "Native hybrid search failed, falling back to manual fusion",
                error=str(e),
            )
            return await self._fallback_hybrid_search(
                query=query,
                query_embedding=query_embedding,
                filters=filters,
                limit=limit,
                offset=offset,
                rerank=rerank,
            )

        # Apply offset
        results = results[offset:]

        # Rerank with Voyage AI if requested
        if rerank and results:
            results = await self._vector_search._rerank_results(query, results)

        # Enrich with repository names
        results = await self._vector_search._enrich_results(db, results)

        # Get facets
        facets = await self._vector_search._get_facets(db, filters)

        search_time_ms = (time.perf_counter() - start_time) * 1000

        return {
            "query": query,
            "total_results": len(results),
            "search_time_ms": round(search_time_ms, 2),
            "results": [self._format_result(r) for r in results[:limit]],
            "facets": facets,
            "search_type": "hybrid_rankfusion",
        }

    def _build_hybrid_pipeline(
        self,
        query: str,
        query_embedding: list[float],
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Build MongoDB aggregation pipeline using $rankFusion.

        Args:
            query: Search query text.
            query_embedding: Query embedding vector.
            filters: Search filters.
            limit: Maximum results.

        Returns:
            Aggregation pipeline for hybrid search.
        """
        # Build filter conditions for both searches
        filter_conditions = self._build_filter_conditions(filters)

        # Vector search sub-pipeline
        vector_search_stage: dict[str, Any] = {
            "$vectorSearch": {
                "index": self._vector_index_name,
                "path": "embedding",
                "queryVector": query_embedding,
                "numCandidates": limit * self._num_candidates_multiplier,
                "limit": limit,
            }
        }
        if filter_conditions:
            vector_search_stage["$vectorSearch"]["filter"] = filter_conditions

        vector_subpipeline = [
            vector_search_stage,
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
            {"$limit": limit},
        ]

        # Full-text search sub-pipeline using Atlas Search
        search_stage: dict[str, Any] = {
            "$search": {
                "index": self._search_index_name,
                "compound": {
                    "should": [
                        {
                            "text": {
                                "query": query,
                                "path": "content",
                                "score": {"boost": {"value": 1.5}},
                            }
                        },
                        {
                            "text": {
                                "query": query,
                                "path": "name",
                                "score": {"boost": {"value": 2.0}},
                            }
                        },
                        {
                            "text": {
                                "query": query,
                                "path": "metadata.signature",
                                "score": {"boost": {"value": 1.8}},
                            }
                        },
                        {
                            "text": {
                                "query": query,
                                "path": "metadata.docstring",
                                "score": {"boost": {"value": 1.0}},
                            }
                        },
                    ],
                    "minimumShouldMatch": 1,
                },
            }
        }

        # Add filter to search if present
        if filters:
            filter_clauses = []
            if filters.get("languages"):
                filter_clauses.append({
                    "text": {
                        "query": filters["languages"],
                        "path": "language",
                    }
                })
            if filters.get("chunk_types"):
                filter_clauses.append({
                    "text": {
                        "query": filters["chunk_types"],
                        "path": "chunk_type",
                    }
                })
            if filter_clauses:
                search_stage["$search"]["compound"]["filter"] = filter_clauses

        text_subpipeline = [
            search_stage,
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
                    "score": {"$meta": "searchScore"},
                }
            },
            {"$limit": limit},
        ]

        # Combine with $rankFusion using RRF
        pipeline = [
            {
                "$rankFusion": {
                    "input": {
                        "pipelines": {
                            "vector": vector_subpipeline,
                            "text": text_subpipeline,
                        }
                    },
                    "combination": {
                        "weights": {
                            "vector": self._vector_weight,
                            "text": self._text_weight,
                        }
                    },
                }
            },
            {"$limit": limit},
        ]

        return pipeline

    def _build_filter_conditions(
        self,
        filters: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        """Build filter conditions for vector search.

        Args:
            filters: Search filters.

        Returns:
            MongoDB filter document or None.
        """
        if not filters:
            return None

        conditions: dict[str, Any] = {}

        if filters.get("languages"):
            conditions["language"] = {"$in": filters["languages"]}

        if filters.get("chunk_types"):
            conditions["chunk_type"] = {"$in": filters["chunk_types"]}

        return conditions if conditions else None

    async def _fallback_hybrid_search(
        self,
        query: str,
        query_embedding: list[float],
        filters: dict[str, Any] | None,
        limit: int,
        offset: int,
        rerank: bool,
    ) -> dict[str, Any]:
        """Fallback to manual RRF when native $rankFusion is unavailable.

        This implements the RRF algorithm manually by:
        1. Running vector search and text search separately
        2. Computing reciprocal rank scores for each result
        3. Combining scores with weights
        4. Sorting by combined score

        Args:
            query: Search query.
            query_embedding: Query embedding vector.
            filters: Search filters.
            limit: Maximum results.
            offset: Result offset.
            rerank: Whether to rerank.

        Returns:
            Search results with manual RRF ranking.
        """
        start_time = time.perf_counter()
        db = get_mongo_database()

        # Execute vector search
        vector_results = await self._execute_vector_search(
            db, query_embedding, filters, limit * 2
        )

        # Execute text search (using $text or regex fallback)
        text_results = await self._execute_text_search(
            db, query, filters, limit * 2
        )

        # Apply manual RRF
        merged_results = self._apply_rrf(
            vector_results=vector_results,
            text_results=text_results,
            limit=limit + offset,
        )

        # Apply offset
        merged_results = merged_results[offset:]

        # Rerank if requested
        if rerank and merged_results:
            merged_results = await self._vector_search._rerank_results(query, merged_results)

        # Enrich results
        merged_results = await self._vector_search._enrich_results(db, merged_results)

        # Get facets
        facets = await self._vector_search._get_facets(db, filters)

        search_time_ms = (time.perf_counter() - start_time) * 1000

        return {
            "query": query,
            "total_results": len(merged_results),
            "search_time_ms": round(search_time_ms, 2),
            "results": [self._format_result(r) for r in merged_results[:limit]],
            "facets": facets,
            "search_type": "hybrid_manual_rrf",
        }

    async def _execute_vector_search(
        self,
        db: Any,
        query_embedding: list[float],
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Execute vector-only search.

        Args:
            db: Database connection.
            query_embedding: Query embedding.
            filters: Search filters.
            limit: Maximum results.

        Returns:
            Vector search results with ranks.
        """
        filter_conditions = self._build_filter_conditions(filters)

        pipeline: list[dict[str, Any]] = [
            {
                "$vectorSearch": {
                    "index": self._vector_index_name,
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

        if filter_conditions:
            pipeline[0]["$vectorSearch"]["filter"] = filter_conditions

        results = await db[settings.mongodb.code_chunks_collection].aggregate(
            pipeline
        ).to_list(length=limit)

        # Add rank for RRF calculation
        for i, result in enumerate(results):
            result["vector_rank"] = i + 1
            result["vector_score"] = result.get("score", 0.0)

        return results

    async def _execute_text_search(
        self,
        db: Any,
        query: str,
        filters: dict[str, Any] | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Execute search using Atlas Search $search operator.

        Args:
            db: Database connection.
            query: Search query.
            filters: Search filters.
            limit: Maximum results.

        Returns:
            Atlas Search results.
        """
        search_stage: dict[str, Any] = {
            "$search": {
                "index": self._search_index_name,
                "compound": {
                    "should": [
                        {"text": {"query": query, "path": "content"}},
                        {"text": {"query": query, "path": "name", "score": {"boost": {"value": 2.0}}}},
                    ],
                    "minimumShouldMatch": 1,
                },
            }
        }

        pipeline = [
            search_stage,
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
                    "score": {"$meta": "searchScore"},
                }
            },
            {"$limit": limit},
        ]

        results = await db[settings.mongodb.code_chunks_collection].aggregate(
            pipeline
        ).to_list(length=limit)

        for i, result in enumerate(results):
            result["text_rank"] = i + 1
            result["text_score"] = result.get("score", 0.0)

        return results

    def _apply_rrf(
        self,
        vector_results: list[dict[str, Any]],
        text_results: list[dict[str, Any]],
        limit: int,
        rank_constant: int = 60,
    ) -> list[dict[str, Any]]:
        """Apply Reciprocal Rank Fusion to combine results.

        RRF Formula: score = Σ (weight / (rank_constant + rank))

        Args:
            vector_results: Results from vector search.
            text_results: Results from text search.
            limit: Maximum results.
            rank_constant: RRF constant (default 60 per MongoDB).

        Returns:
            Combined and sorted results.
        """
        # Index results by document ID
        doc_scores: dict[str, dict[str, Any]] = {}

        # Process vector results
        for result in vector_results:
            doc_id = str(result["_id"])
            rank = result.get("vector_rank", len(vector_results) + 1)
            rrf_score = self._vector_weight / (rank_constant + rank)

            if doc_id not in doc_scores:
                doc_scores[doc_id] = {
                    "doc": result,
                    "rrf_score": 0.0,
                    "vector_rrf": 0.0,
                    "text_rrf": 0.0,
                }

            doc_scores[doc_id]["rrf_score"] += rrf_score
            doc_scores[doc_id]["vector_rrf"] = rrf_score
            doc_scores[doc_id]["vector_score"] = result.get("vector_score", 0.0)

        # Process text results
        for result in text_results:
            doc_id = str(result["_id"])
            rank = result.get("text_rank", len(text_results) + 1)
            rrf_score = self._text_weight / (rank_constant + rank)

            if doc_id not in doc_scores:
                doc_scores[doc_id] = {
                    "doc": result,
                    "rrf_score": 0.0,
                    "vector_rrf": 0.0,
                    "text_rrf": 0.0,
                }

            doc_scores[doc_id]["rrf_score"] += rrf_score
            doc_scores[doc_id]["text_rrf"] = rrf_score
            doc_scores[doc_id]["text_score"] = result.get("text_score", 0.0)

        # Sort by combined RRF score
        sorted_results = sorted(
            doc_scores.values(),
            key=lambda x: x["rrf_score"],
            reverse=True,
        )

        # Build final results
        final_results = []
        for item in sorted_results[:limit]:
            result = item["doc"].copy()
            result["score"] = item["rrf_score"]
            result["vector_rrf_score"] = item.get("vector_rrf", 0.0)
            result["text_rrf_score"] = item.get("text_rrf", 0.0)
            final_results.append(result)

        return final_results

    async def _text_only_search(
        self,
        query: str,
        filters: dict[str, Any] | None,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        """Execute text-only search when embeddings unavailable.

        Args:
            query: Search query.
            filters: Search filters.
            limit: Maximum results.
            offset: Result offset.

        Returns:
            Text search results.
        """
        start_time = time.perf_counter()
        db = get_mongo_database()

        results = await self._execute_text_search(db, query, filters, limit + offset)
        results = results[offset:offset + limit]

        results = await self._vector_search._enrich_results(db, results)
        facets = await self._vector_search._get_facets(db, filters)

        search_time_ms = (time.perf_counter() - start_time) * 1000

        return {
            "query": query,
            "total_results": len(results),
            "search_time_ms": round(search_time_ms, 2),
            "results": [self._format_result(r) for r in results],
            "facets": facets,
            "search_type": "text_only",
        }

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
            "context": None,
            "metadata": {
                "signature": metadata.get("signature"),
                "docstring": metadata.get("docstring"),
            },
            # Debug info for hybrid search
            "search_scores": {
                "vector_rrf": result.get("vector_rrf_score"),
                "text_rrf": result.get("text_rrf_score"),
                "vector_raw": result.get("vector_score"),
                "text_raw": result.get("text_score"),
            } if result.get("vector_rrf_score") or result.get("text_rrf_score") else None,
        }

    async def vector_only_search(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
        rerank: bool = True,
    ) -> dict[str, Any]:
        """Execute vector-only search (semantic search).

        Args:
            query: Search query.
            filters: Search filters.
            limit: Maximum results.
            offset: Result offset.
            rerank: Whether to rerank.

        Returns:
            Vector search results.
        """
        return await self._vector_search.search(
            query=query,
            filters=filters,
            limit=limit,
            offset=offset,
            rerank=rerank,
        )

    async def keyword_search(
        self,
        query: str,
        filters: dict[str, Any] | None = None,
        limit: int = 10,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Execute keyword-only search (full-text search).

        Args:
            query: Search query.
            filters: Search filters.
            limit: Maximum results.
            offset: Result offset.

        Returns:
            Text search results.
        """
        return await self._text_only_search(query, filters, limit, offset)
