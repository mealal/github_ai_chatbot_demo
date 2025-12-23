"""Repositories router for repository management and sync operations."""

from datetime import datetime, timedelta
from typing import Annotated

import httpx
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel

from common.config import get_settings
from common.models.user import User
from common.models.repository import Repository, RepositorySyncStatus
from common.models.sync_job import SyncJob, SyncJobStatus, SyncJobType
from common.utils.database import get_mongo_database
from common.utils.logging import get_logger

from app.dependencies.auth import get_current_active_user

# Jobs older than this are considered stale and will be cleaned up
STALE_JOB_THRESHOLD_MINUTES = 30


def parse_object_id(id_str: str) -> ObjectId:
    """Parse string to ObjectId, raising HTTPException if invalid."""
    try:
        return ObjectId(id_str)
    except InvalidId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid repository ID format",
        )

router = APIRouter()
settings = get_settings()
logger = get_logger(__name__)


# Response models
class RepositoryResponse(BaseModel):
    """Repository response model."""

    id: str
    name: str
    full_name: str
    description: str | None
    url: str
    languages: list[str]
    stars: int
    forks: int
    sync_status: str
    last_sync_at: str | None
    file_count: int
    chunk_count: int


class RepositoryListResponse(BaseModel):
    """Repository list response."""

    repositories: list[RepositoryResponse]
    total: int
    page: int
    page_size: int


class SyncRequest(BaseModel):
    """Sync request model."""

    sync_type: str = "incremental"  # "full" or "incremental"
    priority: int = 5  # 1-10


class SyncResponse(BaseModel):
    """Sync job response."""

    job_id: str
    repository_id: str
    status: str
    position_in_queue: int | None = None


class SyncStatusResponse(BaseModel):
    """Sync status response."""

    job_id: str
    repository_id: str
    status: str
    progress_percentage: float
    files_processed: int
    total_files: int
    chunks_created: int
    error_message: str | None = None


class DiscoverRequest(BaseModel):
    """Discovery request model."""

    force_refresh: bool = False


class DiscoverResponse(BaseModel):
    """Discovery response model."""

    status: str
    repositories_found: int
    repositories: list[dict]


class SyncAllRequest(BaseModel):
    """Sync all request model."""

    sync_type: str = "incremental"
    priority: int = 5


class SyncAllResponse(BaseModel):
    """Sync all response model."""

    status: str
    jobs_created: int
    repository_ids: list[str]


@router.post("/discover", response_model=DiscoverResponse)
async def discover_repositories(
    request: DiscoverRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> DiscoverResponse:
    """Discover repositories from GitHub organization.

    Args:
        request: Discovery request parameters.
        current_user: Current authenticated user.

    Returns:
        Discovery results with list of found repositories.
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{settings.service.github_sync_url}/discover",
                json={"force_refresh": request.force_refresh},
                timeout=120.0,  # Discovery can take a while
            )
            response.raise_for_status()
            data = response.json()
            return DiscoverResponse(
                status=data.get("status", "success"),
                repositories_found=data.get("repositories_found", 0),
                repositories=data.get("repositories", []),
            )
    except httpx.RequestError as e:
        logger.error("Failed to discover repositories", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"GitHub Sync Service unavailable: {str(e)}",
        )
    except httpx.HTTPStatusError as e:
        logger.error("Discovery failed", error=str(e))
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"Discovery failed: {e.response.text}",
        )


@router.post("/sync-all", response_model=SyncAllResponse)
async def sync_all_repositories(
    request: SyncAllRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SyncAllResponse:
    """Trigger synchronization for all repositories.

    Args:
        request: Sync request parameters.
        current_user: Current authenticated user.

    Returns:
        Sync jobs information.
    """
    db = get_mongo_database()
    from bson import ObjectId

    # Get all repositories not currently syncing or pending
    cursor = db[settings.mongodb.repositories_collection].find(
        {"sync_status": {"$nin": [RepositorySyncStatus.SYNCING.value, RepositorySyncStatus.PENDING.value]}}
    )

    jobs_created = 0
    repository_ids = []

    async for repo_doc in cursor:
        repo = Repository.from_mongo(repo_doc)
        repo_obj_id = ObjectId(repo.id)

        # Double-check no pending job exists for this repo
        existing_job = await db[settings.mongodb.sync_jobs_collection].find_one({
            "repository_id": repo_obj_id,
            "status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]},
        })
        if existing_job:
            continue

        # Create sync job
        job = SyncJob(
            _id=str(ObjectId()),
            repository_id=repo.id,
            job_type=SyncJobType.FULL_SYNC if request.sync_type == "full" else SyncJobType.INCREMENTAL_SYNC,
            priority=request.priority,
            triggered_by=current_user.id,
        )

        await db[settings.mongodb.sync_jobs_collection].insert_one(job.to_mongo())

        # Update repository status
        await db[settings.mongodb.repositories_collection].update_one(
            {"_id": repo_obj_id},
            {"$set": {"sync_status": RepositorySyncStatus.PENDING.value}},
        )

        # Notify GitHub Sync Service
        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{settings.service.github_sync_url}/sync",
                    json={"job_id": job.id, "repository_id": repo.id},
                    timeout=5.0,
                )
        except httpx.RequestError as e:
            logger.warning("Failed to notify GitHub Sync Service", error=str(e), repo=repo.id)

        jobs_created += 1
        repository_ids.append(repo.id)

    return SyncAllResponse(
        status="started",
        jobs_created=jobs_created,
        repository_ids=repository_ids,
    )


@router.get("", response_model=RepositoryListResponse)
async def list_repositories(
    current_user: Annotated[User, Depends(get_current_active_user)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    language: str | None = None,
    sync_status: str | None = None,
) -> RepositoryListResponse:
    """List all indexed repositories.

    Args:
        current_user: Current authenticated user.
        page: Page number (1-indexed).
        page_size: Number of items per page.
        language: Filter by language.
        sync_status: Filter by sync status.

    Returns:
        Paginated list of repositories.
    """
    db = get_mongo_database()

    # Build query filter
    query: dict = {}
    if language:
        query["languages"] = language
    if sync_status:
        query["sync_status"] = sync_status

    # Get total count
    total = await db[settings.mongodb.repositories_collection].count_documents(query)

    # Get paginated results
    skip = (page - 1) * page_size
    cursor = db[settings.mongodb.repositories_collection].find(query).skip(skip).limit(page_size).sort("full_name", 1)

    repositories = []
    async for doc in cursor:
        repo = Repository.from_mongo(doc)
        repositories.append(
            RepositoryResponse(
                id=repo.id,
                name=repo.name,
                full_name=repo.full_name,
                description=repo.description,
                url=repo.url,
                languages=repo.languages,
                stars=repo.stars,
                forks=repo.forks,
                sync_status=repo.sync_status.value,
                last_sync_at=repo.last_sync_at.isoformat() if repo.last_sync_at else None,
                file_count=repo.file_count,
                chunk_count=repo.chunk_count,
            )
        )

    return RepositoryListResponse(
        repositories=repositories,
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{repository_id}", response_model=RepositoryResponse)
async def get_repository(
    repository_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> RepositoryResponse:
    """Get repository details.

    Args:
        repository_id: Repository ID.
        current_user: Current authenticated user.

    Returns:
        Repository details.

    Raises:
        HTTPException: If repository not found.
    """
    db = get_mongo_database()
    obj_id = parse_object_id(repository_id)

    doc = await db[settings.mongodb.repositories_collection].find_one({"_id": obj_id})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )

    repo = Repository.from_mongo(doc)
    return RepositoryResponse(
        id=repo.id,
        name=repo.name,
        full_name=repo.full_name,
        description=repo.description,
        url=repo.url,
        languages=repo.languages,
        stars=repo.stars,
        forks=repo.forks,
        sync_status=repo.sync_status.value,
        last_sync_at=repo.last_sync_at.isoformat() if repo.last_sync_at else None,
        file_count=repo.file_count,
        chunk_count=repo.chunk_count,
    )


@router.post("/{repository_id}/sync", response_model=SyncResponse)
async def trigger_sync(
    repository_id: str,
    request: SyncRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SyncResponse:
    """Trigger repository synchronization.

    Args:
        repository_id: Repository ID.
        request: Sync request parameters.
        current_user: Current authenticated user.

    Returns:
        Sync job information.

    Raises:
        HTTPException: If repository not found or sync already in progress.
    """
    db = get_mongo_database()
    obj_id = parse_object_id(repository_id)

    # Check if repository exists
    repo_doc = await db[settings.mongodb.repositories_collection].find_one({"_id": obj_id})
    if not repo_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )

    repo = Repository.from_mongo(repo_doc)

    # Check if sync is already in progress (SYNCING status on repository)
    if repo.sync_status == RepositorySyncStatus.SYNCING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sync already in progress",
        )

    # Clean up stale jobs for this repository (older than threshold)
    stale_threshold = datetime.utcnow() - timedelta(minutes=STALE_JOB_THRESHOLD_MINUTES)
    await db[settings.mongodb.sync_jobs_collection].update_many(
        {
            "repository_id": obj_id,
            "status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]},
            "created_at": {"$lt": stale_threshold},
        },
        {
            "$set": {
                "status": SyncJobStatus.FAILED.value,
                "error_message": "Job timed out",
                "completed_at": datetime.utcnow(),
            }
        },
    )

    # Check if there's already a recent pending job for this repository
    existing_job = await db[settings.mongodb.sync_jobs_collection].find_one({
        "repository_id": obj_id,
        "status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]},
    })

    if existing_job:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Sync already {existing_job['status']}",
        )

    # Create sync job
    job = SyncJob(
        _id=str(ObjectId()),
        repository_id=repository_id,
        job_type=SyncJobType.FULL_SYNC if request.sync_type == "full" else SyncJobType.INCREMENTAL_SYNC,
        priority=request.priority,
        triggered_by=current_user.id,
    )

    await db[settings.mongodb.sync_jobs_collection].insert_one(job.to_mongo())

    # Update repository status
    await db[settings.mongodb.repositories_collection].update_one(
        {"_id": obj_id},
        {"$set": {"sync_status": RepositorySyncStatus.PENDING.value}},
    )

    # Forward to GitHub Sync Service (async via message queue in production)
    # For now, we'll make an HTTP call
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{settings.service.github_sync_url}/sync",
                json={"job_id": job.id, "repository_id": repository_id},
                timeout=5.0,
            )
    except httpx.RequestError as e:
        logger.warning("Failed to notify GitHub Sync Service", error=str(e))

    # Get queue position
    pending_count = await db[settings.mongodb.sync_jobs_collection].count_documents(
        {"status": SyncJobStatus.PENDING.value, "priority": {"$gte": request.priority}}
    )

    return SyncResponse(
        job_id=job.id,
        repository_id=repository_id,
        status=job.status.value,
        position_in_queue=pending_count,
    )


@router.get("/{repository_id}/sync/status", response_model=SyncStatusResponse)
async def get_sync_status(
    repository_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> SyncStatusResponse:
    """Get repository sync status.

    Returns the repository's current sync status. If a sync job exists,
    includes job progress details. The status reflects the repository state,
    which may be affected by syncs triggered by other users.

    Args:
        repository_id: Repository ID.
        current_user: Current authenticated user.

    Returns:
        Current sync status.

    Raises:
        HTTPException: If repository not found.
    """
    db = get_mongo_database()
    repo_obj_id = parse_object_id(repository_id)

    # Get repository to check its current sync status
    repo_doc = await db[settings.mongodb.repositories_collection].find_one({"_id": repo_obj_id})
    if not repo_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )

    repo = Repository.from_mongo(repo_doc)

    # Get most recent sync job (repository_id is stored as ObjectId)
    job_doc = await db[settings.mongodb.sync_jobs_collection].find_one(
        {"repository_id": repo_obj_id},
        sort=[("created_at", -1)],
    )

    # If no job exists, return repository status with defaults
    if not job_doc:
        return SyncStatusResponse(
            job_id="",
            repository_id=repository_id,
            status=repo.sync_status.value,
            progress_percentage=0.0 if repo.sync_status != RepositorySyncStatus.COMPLETED else 100.0,
            files_processed=repo.file_count if repo.sync_status == RepositorySyncStatus.COMPLETED else 0,
            total_files=repo.file_count,
            chunks_created=repo.chunk_count if repo.sync_status == RepositorySyncStatus.COMPLETED else 0,
            error_message=None,
        )

    job = SyncJob.from_mongo(job_doc)

    # Use repository sync_status as the source of truth, but include job details
    # This ensures the status reflects the repository state (which other users can affect)
    status_value = repo.sync_status.value

    return SyncStatusResponse(
        job_id=job.id,
        repository_id=repository_id,
        status=status_value,
        progress_percentage=job.progress_percentage,
        files_processed=job.progress.processed_files,
        total_files=job.progress.total_files,
        chunks_created=job.progress.chunks_created,
        error_message=job.error_message,
    )


@router.get("/{repository_id}/stats")
async def get_repository_stats(
    repository_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> dict:
    """Get repository statistics.

    Args:
        repository_id: Repository ID.
        current_user: Current authenticated user.

    Returns:
        Repository statistics.
    """
    db = get_mongo_database()
    obj_id = parse_object_id(repository_id)

    # Get repository
    repo_doc = await db[settings.mongodb.repositories_collection].find_one({"_id": obj_id})
    if not repo_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )

    # Get language distribution (repository_id stored as ObjectId in code_chunks)
    pipeline = [
        {"$match": {"repository_id": obj_id}},
        {"$group": {"_id": "$language", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    language_stats = await db[settings.mongodb.code_chunks_collection].aggregate(pipeline).to_list(length=100)

    # Get chunk type distribution
    pipeline = [
        {"$match": {"repository_id": obj_id}},
        {"$group": {"_id": "$chunk_type", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
    ]
    chunk_type_stats = await db[settings.mongodb.code_chunks_collection].aggregate(pipeline).to_list(length=100)

    return {
        "repository_id": repository_id,
        "file_count": repo_doc.get("file_count", 0),
        "chunk_count": repo_doc.get("chunk_count", 0),
        "languages": {stat["_id"]: stat["count"] for stat in language_stats},
        "chunk_types": {stat["_id"]: stat["count"] for stat in chunk_type_stats},
    }
