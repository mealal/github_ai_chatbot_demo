"""GitHub Sync Service main application."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import AsyncGenerator

from bson import ObjectId
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

from common.config import get_settings
from common.models.repository import RepositorySyncStatus
from common.models.sync_job import SyncJobStatus
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection, get_mongo_database

from app.services.github_client import GitHubClient
from app.services.sync_manager import SyncManager

settings = get_settings()
logger = get_logger(__name__)

# Stale job threshold - jobs older than this are considered failed
STALE_JOB_THRESHOLD_MINUTES = 30

# Global instances
github_client: GitHubClient | None = None
sync_manager: SyncManager | None = None


async def cleanup_stale_jobs() -> dict:
    """Clean up stale jobs that are stuck in pending/running state.

    This handles cases where:
    - Service crashed during a sync
    - Job got stuck due to network issues
    - Previous sync didn't complete properly

    Returns:
        Cleanup statistics.
    """
    db = get_mongo_database()
    stale_threshold = datetime.utcnow() - timedelta(minutes=STALE_JOB_THRESHOLD_MINUTES)

    # Find stale jobs
    stale_jobs_cursor = db[settings.mongodb.sync_jobs_collection].find({
        "status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]},
        "created_at": {"$lt": stale_threshold},
    })

    stale_jobs = await stale_jobs_cursor.to_list(length=1000)
    jobs_cleaned = 0
    repos_reset = 0

    for job_doc in stale_jobs:
        job_id = job_doc["_id"]
        repo_id = job_doc.get("repository_id")

        # Mark job as failed
        await db[settings.mongodb.sync_jobs_collection].update_one(
            {"_id": job_id},
            {
                "$set": {
                    "status": SyncJobStatus.FAILED.value,
                    "error_message": f"Job timed out after {STALE_JOB_THRESHOLD_MINUTES} minutes (cleaned up on service restart)",
                    "completed_at": datetime.utcnow(),
                }
            },
        )
        jobs_cleaned += 1

        # Reset repository status if it's stuck in SYNCING or PENDING
        if repo_id:
            result = await db[settings.mongodb.repositories_collection].update_one(
                {
                    "_id": repo_id if isinstance(repo_id, ObjectId) else ObjectId(repo_id),
                    "sync_status": {"$in": [RepositorySyncStatus.SYNCING.value, RepositorySyncStatus.PENDING.value]},
                },
                {"$set": {"sync_status": RepositorySyncStatus.FAILED.value}},
            )
            if result.modified_count > 0:
                repos_reset += 1

        logger.info(
            "Cleaned up stale job",
            job_id=str(job_id),
            repository_id=str(repo_id) if repo_id else None,
        )

    if jobs_cleaned > 0:
        logger.warning(
            "Cleaned up stale jobs on startup",
            jobs_cleaned=jobs_cleaned,
            repos_reset=repos_reset,
        )

    return {
        "jobs_cleaned": jobs_cleaned,
        "repos_reset": repos_reset,
    }


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global github_client, sync_manager

    # Startup
    setup_logging(
        service_name="github-sync-service",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting GitHub Sync Service", port=8001)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    # Clean up any stale jobs from previous runs
    cleanup_result = await cleanup_stale_jobs()
    logger.info("Startup cleanup complete", **cleanup_result)

    # Initialize GitHub client and sync manager
    github_client = GitHubClient()
    sync_manager = SyncManager(github_client)

    yield

    # Shutdown
    logger.info("Shutting down GitHub Sync Service")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="GitHub Sync Service",
    description="Service for synchronizing GitHub repositories",
    version="0.1.0",
    lifespan=lifespan,
)


# Request/Response models
class DiscoverRequest(BaseModel):
    """Repository discovery request."""

    force_refresh: bool = False


class SyncRequest(BaseModel):
    """Sync request from API Gateway."""

    job_id: str
    repository_id: str


class SyncResponse(BaseModel):
    """Sync response."""

    job_id: str
    status: str
    message: str


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint."""
    return {"status": "healthy", "service": "github-sync-service"}


@app.post("/discover")
async def discover_repositories(request: DiscoverRequest) -> dict:
    """Discover and index all repositories in the organization.

    Args:
        request: Discovery request parameters.

    Returns:
        Discovery results.
    """
    if not github_client:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub client not initialized",
        )

    logger.info("Starting repository discovery", org=settings.github.org_name)

    try:
        repos = await github_client.discover_repositories(
            force_refresh=request.force_refresh
        )
        return {
            "status": "success",
            "repositories_found": len(repos),
            "repositories": [
                {
                    "name": repo.name,
                    "full_name": repo.full_name,
                    "stars": repo.stars,
                    "language": repo.languages[0] if repo.languages else None,
                }
                for repo in repos
            ],
        }
    except Exception as e:
        logger.error("Repository discovery failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Discovery failed: {str(e)}",
        )


@app.post("/sync", response_model=SyncResponse)
async def sync_repository(request: SyncRequest) -> SyncResponse:
    """Start repository synchronization.

    Args:
        request: Sync request with job and repository IDs.

    Returns:
        Sync status.
    """
    if not sync_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sync manager not initialized",
        )

    logger.info("Starting sync", job_id=request.job_id, repository_id=request.repository_id)

    try:
        await sync_manager.start_sync(request.job_id, request.repository_id)
        return SyncResponse(
            job_id=request.job_id,
            status="started",
            message="Sync job started successfully",
        )
    except Exception as e:
        logger.error("Sync failed to start", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sync failed: {str(e)}",
        )


@app.get("/sync/{job_id}/status")
async def get_sync_status(job_id: str) -> dict:
    """Get sync job status.

    Args:
        job_id: Sync job ID.

    Returns:
        Job status details.
    """
    if not sync_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sync manager not initialized",
        )

    status_info = await sync_manager.get_job_status(job_id)
    if not status_info:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    return status_info


@app.get("/rate-limit")
async def get_rate_limit() -> dict:
    """Get current GitHub API rate limit status.

    Returns:
        Rate limit information.
    """
    if not github_client:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub client not initialized",
        )

    return github_client.get_rate_limit()


@app.post("/cleanup")
async def trigger_cleanup() -> dict:
    """Manually trigger cleanup of stale jobs.

    This endpoint can be called to clean up jobs that are stuck
    in pending/running state for longer than the threshold.

    Returns:
        Cleanup statistics.
    """
    result = await cleanup_stale_jobs()
    return {
        "status": "completed",
        **result,
    }


@app.get("/jobs/active")
async def get_active_jobs() -> dict:
    """Get list of currently active sync jobs.

    Returns:
        Active jobs information.
    """
    db = get_mongo_database()

    # Get pending and running jobs
    cursor = db[settings.mongodb.sync_jobs_collection].find(
        {"status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]}},
        sort=[("created_at", -1)],
    )

    jobs = []
    async for job_doc in cursor:
        job_age_minutes = (datetime.utcnow() - job_doc["created_at"]).total_seconds() / 60
        jobs.append({
            "job_id": str(job_doc["_id"]),
            "repository_id": str(job_doc.get("repository_id", "")),
            "status": job_doc["status"],
            "created_at": job_doc["created_at"].isoformat(),
            "age_minutes": round(job_age_minutes, 1),
            "is_stale": job_age_minutes > STALE_JOB_THRESHOLD_MINUTES,
            "progress": job_doc.get("progress", {}),
        })

    # Count by status
    pending_count = sum(1 for j in jobs if j["status"] == SyncJobStatus.PENDING.value)
    running_count = sum(1 for j in jobs if j["status"] == SyncJobStatus.RUNNING.value)
    stale_count = sum(1 for j in jobs if j["is_stale"])

    return {
        "total_active": len(jobs),
        "pending": pending_count,
        "running": running_count,
        "stale": stale_count,
        "stale_threshold_minutes": STALE_JOB_THRESHOLD_MINUTES,
        "jobs": jobs,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=8001,
        reload=settings.service.debug,
    )
