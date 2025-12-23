"""Search Service main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.services.vector_search import VectorSearchService
from app.services.hybrid_search import HybridSearchService
from app.services.index_manager import IndexManager

settings = get_settings()
logger = get_logger(__name__)

# Global instances
vector_search: VectorSearchService | None = None
hybrid_search: HybridSearchService | None = None
index_manager: IndexManager | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global vector_search, hybrid_search, index_manager

    # Startup
    setup_logging(
        service_name="search-service",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting Search Service", port=8004)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    # Initialize index manager and ensure indexes exist
    index_manager = IndexManager()
    try:
        index_result = await index_manager.ensure_indexes()
        logger.info("Index initialization complete", result=index_result)
    except Exception as e:
        logger.warning("Index initialization failed, search may be limited", error=str(e))

    # Initialize search services
    vector_search = VectorSearchService()
    hybrid_search = HybridSearchService(vector_search)

    yield

    # Shutdown
    logger.info("Shutting down Search Service")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="Search Service",
    description="Service for vector and hybrid code search",
    version="0.1.0",
    lifespan=lifespan,
)


# Request/Response models
class SearchFilters(BaseModel):
    """Search filter options."""

    repositories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    chunk_types: list[str] = Field(default_factory=list)
    file_extensions: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    """Search request model."""

    query: str
    search_type: str = "hybrid"
    filters: SearchFilters = Field(default_factory=SearchFilters)
    limit: int = Field(10, ge=1, le=50)
    offset: int = Field(0, ge=0)
    rerank: bool = True
    include_context: bool = True


class CodeContext(BaseModel):
    """Code context around a match."""

    before: str | None = None
    after: str | None = None


class ChunkMetadata(BaseModel):
    """Chunk metadata."""

    signature: str | None = None
    docstring: str | None = None


class SearchResult(BaseModel):
    """Individual search result."""

    chunk_id: str
    score: float
    rerank_score: float | None = None
    content: str
    chunk_type: str
    name: str | None = None
    file_path: str
    repository: str
    language: str
    start_line: int
    end_line: int
    context: CodeContext | None = None
    metadata: ChunkMetadata


class FacetItem(BaseModel):
    """Facet item for aggregation."""

    name: str
    count: int


class SearchFacets(BaseModel):
    """Search result facets."""

    languages: list[FacetItem] = Field(default_factory=list)
    repositories: list[FacetItem] = Field(default_factory=list)
    chunk_types: list[FacetItem] = Field(default_factory=list)


class SearchResponse(BaseModel):
    """Search response model."""

    query: str
    total_results: int
    search_time_ms: float
    results: list[SearchResult]
    facets: SearchFacets


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "search-service"}


@app.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    """Execute code search.

    Args:
        request: Search request parameters.

    Returns:
        Search results.
    """
    if not hybrid_search:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search service not initialized",
        )

    logger.info(
        "Search request",
        query=request.query,
        search_type=request.search_type,
    )

    try:
        if request.search_type == "semantic":
            results = await vector_search.search(
                query=request.query,
                filters=request.filters.model_dump(),
                limit=request.limit,
                offset=request.offset,
                rerank=request.rerank,
            )
        elif request.search_type == "hybrid":
            results = await hybrid_search.search(
                query=request.query,
                filters=request.filters.model_dump(),
                limit=request.limit,
                offset=request.offset,
                rerank=request.rerank,
            )
        else:
            # Keyword search only
            results = await hybrid_search.keyword_search(
                query=request.query,
                filters=request.filters.model_dump(),
                limit=request.limit,
                offset=request.offset,
            )

        return SearchResponse(**results)

    except Exception as e:
        error_str = str(e)
        # Handle case where collection doesn't exist or is empty
        if "no such collection" in error_str.lower() or "index not found" in error_str.lower():
            logger.warning("Collection not found or empty, returning empty results", error=error_str)
            return SearchResponse(
                query=request.query,
                total_results=0,
                search_time_ms=0.0,
                results=[],
                facets=SearchFacets(),
            )
        logger.error("Search failed", error=error_str)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {error_str}",
        )


@app.get("/index/status")
async def get_index_status() -> dict:
    """Get search index status.

    Returns:
        Index status information including vector and search indexes.
    """
    if not index_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search service not initialized",
        )

    # Get both index manager status and vector search stats
    index_status = await index_manager.get_index_status()

    if vector_search:
        vector_stats = await vector_search.get_index_status()
        index_status["document_stats"] = vector_stats

    return index_status


@app.post("/index/ensure")
async def ensure_indexes() -> dict:
    """Ensure all required indexes exist.

    Creates missing indexes for vector search and full-text search.

    Returns:
        Index creation results.
    """
    if not index_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search service not initialized",
        )

    try:
        result = await index_manager.ensure_indexes()
        return {"status": "success", "result": result}
    except Exception as e:
        logger.error("Index creation failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Index creation failed: {str(e)}",
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8004,
        reload=settings.service.debug,
    )
