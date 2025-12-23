"""Embedding Service main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.services.voyage_client import VoyageClient
from app.services.batch_processor import BatchProcessor

settings = get_settings()
logger = get_logger(__name__)

# Global instances
voyage_client: VoyageClient | None = None
batch_processor: BatchProcessor | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global voyage_client, batch_processor

    # Startup
    setup_logging(
        service_name="embedding-service",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting Embedding Service", port=8003)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    # Initialize Voyage AI client
    voyage_client = VoyageClient()
    batch_processor = BatchProcessor(voyage_client)

    yield

    # Shutdown
    logger.info("Shutting down Embedding Service")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="Embedding Service",
    description="Service for generating embeddings using Voyage AI",
    version="0.1.0",
    lifespan=lifespan,
)


# Request/Response models
class ChunkData(BaseModel):
    """Chunk data for embedding."""

    chunk_id: str
    content: str
    language: str
    metadata: dict = Field(default_factory=dict)


class EmbedRequest(BaseModel):
    """Embedding request."""

    chunks: list[ChunkData]


class EmbedResult(BaseModel):
    """Embedding result for a single chunk."""

    chunk_id: str
    success: bool
    error: str | None = None


class EmbedResponse(BaseModel):
    """Embedding response."""

    total: int
    successful: int
    failed: int
    results: list[EmbedResult]


class QueryEmbedRequest(BaseModel):
    """Query embedding request."""

    query: str
    input_type: str = "query"


class QueryEmbedResponse(BaseModel):
    """Query embedding response."""

    query: str
    embedding: list[float]
    dimensions: int


class RerankRequest(BaseModel):
    """Reranking request."""

    query: str
    documents: list[str]
    top_k: int = 10


class RerankResult(BaseModel):
    """Reranking result."""

    index: int
    score: float
    document: str


class RerankResponse(BaseModel):
    """Reranking response."""

    query: str
    results: list[RerankResult]


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "embedding-service"}


@app.post("/embed", response_model=EmbedResponse)
async def embed_chunks(request: EmbedRequest) -> EmbedResponse:
    """Generate embeddings for code chunks.

    Args:
        request: Embedding request with chunks.

    Returns:
        Embedding results.
    """
    if not batch_processor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Batch processor not initialized",
        )

    logger.info("Embedding request", chunk_count=len(request.chunks))

    try:
        # Convert Pydantic models to dicts for batch processor
        chunks_data = [chunk.model_dump() for chunk in request.chunks]
        results = await batch_processor.process_chunks(chunks_data)

        successful = sum(1 for r in results if r["success"])
        failed = len(results) - successful

        logger.info("Embedding complete", successful=successful, failed=failed)

        return EmbedResponse(
            total=len(request.chunks),
            successful=successful,
            failed=failed,
            results=[
                EmbedResult(
                    chunk_id=r["chunk_id"],
                    success=r["success"],
                    error=r.get("error"),
                )
                for r in results
            ],
        )
    except Exception as e:
        logger.error("Embedding failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Embedding failed: {str(e)}",
        )


@app.post("/embed/query", response_model=QueryEmbedResponse)
async def embed_query(request: QueryEmbedRequest) -> QueryEmbedResponse:
    """Generate embedding for a search query.

    Args:
        request: Query embedding request.

    Returns:
        Query embedding.
    """
    if not voyage_client:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voyage client not initialized",
        )

    try:
        embedding = await voyage_client.embed_query(request.query)

        return QueryEmbedResponse(
            query=request.query,
            embedding=embedding,
            dimensions=len(embedding),
        )
    except Exception as e:
        logger.error("Query embedding failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Query embedding failed: {str(e)}",
        )


@app.post("/rerank", response_model=RerankResponse)
async def rerank_results(request: RerankRequest) -> RerankResponse:
    """Rerank search results using Voyage AI.

    Args:
        request: Reranking request.

    Returns:
        Reranked results.
    """
    if not voyage_client:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voyage client not initialized",
        )

    try:
        reranked = await voyage_client.rerank(
            query=request.query,
            documents=request.documents,
            top_k=request.top_k,
        )

        return RerankResponse(
            query=request.query,
            results=[
                RerankResult(
                    index=r["index"],
                    score=r["score"],
                    document=r["document"],
                )
                for r in reranked
            ],
        )
    except Exception as e:
        logger.error("Reranking failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Reranking failed: {str(e)}",
        )


@app.get("/models")
async def get_models() -> dict:
    """Get available embedding and reranking models.

    Returns:
        Available models.
    """
    return {
        "embedding_model": settings.voyage.embedding_model,
        "rerank_model": settings.voyage.rerank_model,
        "embedding_dimensions": settings.voyage.embedding_dimensions,
    }


class ReembedRequest(BaseModel):
    """Re-embed request."""

    repository_id: str | None = None


class ReembedResponse(BaseModel):
    """Re-embed response."""

    processed: int
    successful: int
    failed: int


@app.post("/reembed", response_model=ReembedResponse)
async def reembed_chunks(request: ReembedRequest) -> ReembedResponse:
    """Re-embed all chunks, optionally filtered by repository.

    Args:
        request: Re-embed request with optional repository filter.

    Returns:
        Processing statistics.
    """
    if not batch_processor:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Batch processor not initialized",
        )

    logger.info("Re-embed request", repository_id=request.repository_id)

    try:
        result = await batch_processor.reembed_all(request.repository_id)

        logger.info(
            "Re-embed complete",
            processed=result["processed"],
            successful=result["successful"],
            failed=result["failed"],
        )

        return ReembedResponse(**result)
    except Exception as e:
        logger.error("Re-embed failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Re-embed failed: {str(e)}",
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8003,
        reload=settings.service.debug,
    )
