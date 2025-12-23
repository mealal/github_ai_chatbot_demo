"""Search router for code search operations."""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from common.config import get_settings
from common.models.user import User
from common.utils.logging import get_logger

from app.dependencies.auth import get_current_active_user

router = APIRouter()
settings = get_settings()
logger = get_logger(__name__)


# Request/Response models
class SearchFilters(BaseModel):
    """Search filter options."""

    repositories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    chunk_types: list[str] = Field(default_factory=list)
    file_extensions: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    """Search request model."""

    query: str = Field(..., min_length=1, max_length=1000)
    search_type: str = Field("hybrid", pattern="^(semantic|keyword|hybrid)$")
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


@router.post("", response_model=SearchResponse)
async def search(
    request: SearchRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SearchResponse:
    """Execute code search.

    Args:
        request: Search request parameters.
        current_user: Current authenticated user.

    Returns:
        Search results with facets.
    """
    logger.info(
        "Search request",
        query=request.query,
        search_type=request.search_type,
        user_id=current_user.id,
    )

    # Forward to Search Service
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.service.search_service_url}/search",
                json=request.model_dump(),
                timeout=30.0,
            )
            response.raise_for_status()
            return SearchResponse(**response.json())
    except httpx.RequestError as e:
        logger.error("Search service request failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Search service unavailable",
        )
    except httpx.HTTPStatusError as e:
        logger.error("Search service error", status_code=e.response.status_code)
        raise HTTPException(
            status_code=e.response.status_code,
            detail=e.response.json().get("detail", "Search failed"),
        )


@router.post("/semantic", response_model=SearchResponse)
async def semantic_search(
    request: SearchRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SearchResponse:
    """Execute semantic (vector-only) search.

    Args:
        request: Search request parameters.
        current_user: Current authenticated user.

    Returns:
        Semantic search results.
    """
    request.search_type = "semantic"
    return await search(request, current_user)


@router.post("/hybrid", response_model=SearchResponse)
async def hybrid_search(
    request: SearchRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SearchResponse:
    """Execute hybrid (vector + keyword) search.

    Args:
        request: Search request parameters.
        current_user: Current authenticated user.

    Returns:
        Hybrid search results.
    """
    request.search_type = "hybrid"
    return await search(request, current_user)


@router.get("/suggestions")
async def get_suggestions(
    q: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> dict:
    """Get search suggestions based on partial query.

    Args:
        q: Partial query string.
        current_user: Current authenticated user.

    Returns:
        Search suggestions.
    """
    if len(q) < 2:
        return {"suggestions": []}

    # In production, this would query an autocomplete index
    # For now, return common programming terms
    suggestions = [
        f"{q} function",
        f"{q} class",
        f"{q} implementation",
        f"how to {q}",
        f"{q} example",
    ]

    return {"suggestions": suggestions[:5]}
