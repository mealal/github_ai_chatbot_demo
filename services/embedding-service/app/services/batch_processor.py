"""Batch processor for embedding chunks."""

import asyncio
from typing import Any

from common.config import get_settings
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

from app.services.voyage_client import VoyageClient

settings = get_settings()
logger = get_logger(__name__)


class BatchProcessor:
    """Processor for batching embedding requests."""

    def __init__(self, voyage_client: VoyageClient) -> None:
        """Initialize batch processor.

        Args:
            voyage_client: Voyage AI client instance.
        """
        self._voyage = voyage_client
        self._batch_size = settings.voyage.batch_size

    async def process_chunks(
        self,
        chunks: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Process a list of chunks and generate embeddings.

        Args:
            chunks: List of chunk data dictionaries.

        Returns:
            List of processing results.
        """
        results: list[dict[str, Any]] = []
        db = get_mongo_database()

        # Process in batches
        for i in range(0, len(chunks), self._batch_size):
            batch = chunks[i:i + self._batch_size]
            batch_results = await self._process_batch(batch, db)
            results.extend(batch_results)

        return results

    async def _process_batch(
        self,
        batch: list[dict[str, Any]],
        db: Any,
    ) -> list[dict[str, Any]]:
        """Process a single batch of chunks.

        Args:
            batch: Batch of chunk data.
            db: Database connection.

        Returns:
            List of batch results.
        """
        results: list[dict[str, Any]] = []

        try:
            # Extract content for embedding
            contents = [chunk["content"] for chunk in batch]

            # Generate embeddings
            embeddings = await self._voyage.embed_documents(contents)

            # Update each chunk with its embedding
            for chunk, embedding in zip(batch, embeddings):
                try:
                    await self._update_chunk_embedding(
                        db,
                        chunk["chunk_id"],
                        embedding,
                    )
                    results.append({
                        "chunk_id": chunk["chunk_id"],
                        "success": True,
                    })
                except Exception as e:
                    logger.error(
                        "Failed to update chunk embedding",
                        chunk_id=chunk["chunk_id"],
                        error=str(e),
                    )
                    results.append({
                        "chunk_id": chunk["chunk_id"],
                        "success": False,
                        "error": str(e),
                    })

        except Exception as e:
            logger.error("Batch embedding failed", error=str(e))
            # Mark all chunks in batch as failed
            for chunk in batch:
                results.append({
                    "chunk_id": chunk["chunk_id"],
                    "success": False,
                    "error": str(e),
                })

        return results

    async def _update_chunk_embedding(
        self,
        db: Any,
        chunk_id: str,
        embedding: list[float],
    ) -> None:
        """Update a chunk's embedding in the database.

        Args:
            db: Database connection.
            chunk_id: Chunk ID.
            embedding: Embedding vector.
        """
        from bson import ObjectId

        # Try ObjectId first (most common case)
        try:
            obj_id = ObjectId(chunk_id)
            result = await db[settings.mongodb.code_chunks_collection].update_one(
                {"_id": obj_id},
                {"$set": {"embedding": embedding}},
            )
            if result.matched_count > 0:
                return
        except Exception:
            pass

        # Fallback to string ID
        result = await db[settings.mongodb.code_chunks_collection].update_one(
            {"_id": chunk_id},
            {"$set": {"embedding": embedding}},
        )

        if result.matched_count == 0:
            logger.warning("Chunk not found for embedding update", chunk_id=chunk_id)

    async def process_single(
        self,
        content: str,
        chunk_id: str | None = None,
    ) -> list[float]:
        """Process a single piece of content.

        Args:
            content: Text content to embed.
            chunk_id: Optional chunk ID to update in database.

        Returns:
            Embedding vector.
        """
        embeddings = await self._voyage.embed_documents([content])

        if embeddings and chunk_id:
            db = get_mongo_database()
            await self._update_chunk_embedding(db, chunk_id, embeddings[0])

        return embeddings[0] if embeddings else []

    async def reembed_all(self, repository_id: str | None = None) -> dict:
        """Re-embed all chunks, optionally filtered by repository.

        Args:
            repository_id: Optional repository ID to filter.

        Returns:
            Processing statistics.
        """
        from bson import ObjectId
        db = get_mongo_database()

        query = {}
        if repository_id:
            query["repository_id"] = ObjectId(repository_id)

        # Get all chunks
        cursor = db[settings.mongodb.code_chunks_collection].find(
            query,
            {"_id": 1, "content": 1},
        )

        chunks = []
        async for doc in cursor:
            chunks.append({
                "chunk_id": str(doc["_id"]),
                "content": doc["content"],
            })

        if not chunks:
            return {"processed": 0, "successful": 0, "failed": 0}

        logger.info("Re-embedding chunks", count=len(chunks))

        results = await self.process_chunks(chunks)
        successful = sum(1 for r in results if r["success"])

        return {
            "processed": len(chunks),
            "successful": successful,
            "failed": len(chunks) - successful,
        }
