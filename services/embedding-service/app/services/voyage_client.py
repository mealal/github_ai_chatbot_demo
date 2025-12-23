"""Voyage AI client for embeddings and reranking."""

import asyncio
from typing import Any

import voyageai

from common.config import get_settings
from common.utils.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)


class VoyageClient:
    """Client for Voyage AI API."""

    def __init__(self) -> None:
        """Initialize Voyage AI client."""
        self._client = voyageai.Client(api_key=settings.voyage.api_key)
        self._async_client = voyageai.AsyncClient(api_key=settings.voyage.api_key)
        self._embedding_model = settings.voyage.embedding_model
        self._rerank_model = settings.voyage.rerank_model
        self._batch_size = settings.voyage.batch_size

    async def embed_texts(
        self,
        texts: list[str],
        input_type: str = "document",
    ) -> list[list[float]]:
        """Generate embeddings for a list of texts.

        Args:
            texts: List of text strings to embed.
            input_type: Type of input ("document" for code, "query" for search).

        Returns:
            List of embedding vectors.
        """
        if not texts:
            return []

        logger.debug("Generating embeddings", count=len(texts), model=self._embedding_model)

        try:
            # Process in batches
            all_embeddings: list[list[float]] = []

            for i in range(0, len(texts), self._batch_size):
                batch = texts[i:i + self._batch_size]

                result = await self._async_client.embed(
                    texts=batch,
                    model=self._embedding_model,
                    input_type=input_type,
                )

                all_embeddings.extend(result.embeddings)

                # Small delay between batches to avoid rate limiting
                if i + self._batch_size < len(texts):
                    await asyncio.sleep(0.1)

            logger.debug("Embeddings generated", count=len(all_embeddings))
            return all_embeddings

        except Exception as e:
            logger.error("Voyage AI embedding error", error=str(e))
            raise

    async def embed_query(self, query: str) -> list[float]:
        """Generate embedding for a search query.

        Args:
            query: Search query string.

        Returns:
            Embedding vector.
        """
        embeddings = await self.embed_texts([query], input_type="query")
        return embeddings[0] if embeddings else []

    async def embed_documents(self, documents: list[str]) -> list[list[float]]:
        """Generate embeddings for documents (code chunks).

        Args:
            documents: List of document strings.

        Returns:
            List of embedding vectors.
        """
        return await self.embed_texts(documents, input_type="document")

    async def rerank(
        self,
        query: str,
        documents: list[str],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """Rerank documents based on relevance to query.

        Args:
            query: Search query.
            documents: List of documents to rerank.
            top_k: Number of top results to return.

        Returns:
            List of reranked results with scores.
        """
        if not documents:
            return []

        logger.debug("Reranking documents", count=len(documents), model=self._rerank_model)

        try:
            result = await self._async_client.rerank(
                query=query,
                documents=documents,
                model=self._rerank_model,
                top_k=min(top_k, len(documents)),
            )

            reranked = [
                {
                    "index": r.index,
                    "score": r.relevance_score,
                    "document": documents[r.index],
                }
                for r in result.results
            ]

            logger.debug("Reranking complete", results=len(reranked))
            return reranked

        except Exception as e:
            logger.error("Voyage AI reranking error", error=str(e))
            raise

    def get_embedding_dimensions(self) -> int:
        """Get embedding vector dimensions.

        Returns:
            Number of dimensions in embedding vectors.
        """
        return settings.voyage.embedding_dimensions
