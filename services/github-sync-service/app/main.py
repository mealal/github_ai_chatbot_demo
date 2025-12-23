"""GitHub Sync Service main application."""

import asyncio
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

# Stale job detection settings
# Jobs without progress updates for this duration are considered stale
STALE_JOB_THRESHOLD_MINUTES = 3
# Fallback threshold for jobs without updated_at (legacy jobs or initial state)
LEGACY_STALE_JOB_THRESHOLD_MINUTES = 30
# How often to check for stale jobs (in seconds)
STALE_JOB_CHECK_INTERVAL = 60

# Background task handle
_stale_job_monitor_task: asyncio.Task | None = None

# Global instances
github_client: GitHubClient | None = None
sync_manager: SyncManager | None = None


async def cleanup_stale_jobs(is_startup: bool = False) -> dict:
    """Clean up stale jobs that are stuck in pending/running state.

    A job is considered stale if:
    - It has updated_at and hasn't been updated for STALE_JOB_THRESHOLD_MINUTES (3 min)
    - It has no updated_at (legacy) and created_at is older than LEGACY_STALE_JOB_THRESHOLD_MINUTES (30 min)

    This handles cases where:
    - Service crashed during a sync
    - Job got stuck due to network issues
    - Previous sync didn't complete properly

    Args:
        is_startup: Whether this is being called during service startup.

    Returns:
        Cleanup statistics.
    """
    db = get_mongo_database()
    now = datetime.utcnow()
    stale_threshold = now - timedelta(minutes=STALE_JOB_THRESHOLD_MINUTES)
    legacy_stale_threshold = now - timedelta(minutes=LEGACY_STALE_JOB_THRESHOLD_MINUTES)

    # Find stale jobs using updated_at for active detection
    # Or fallback to created_at for legacy jobs without updated_at
    stale_jobs_cursor = db[settings.mongodb.sync_jobs_collection].find({
        "status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]},
        "$or": [
            # Jobs with updated_at that haven't been updated recently
            {"updated_at": {"$lt": stale_threshold, "$ne": None}},
            # Legacy jobs without updated_at - use created_at with longer threshold
            {"updated_at": None, "created_at": {"$lt": legacy_stale_threshold}},
            # Jobs where updated_at doesn't exist at all
            {"updated_at": {"$exists": False}, "created_at": {"$lt": legacy_stale_threshold}},
        ],
    })

    stale_jobs = await stale_jobs_cursor.to_list(length=1000)
    jobs_cleaned = 0
    repos_reset = 0

    for job_doc in stale_jobs:
        job_id = job_doc["_id"]
        repo_id = job_doc.get("repository_id")
        updated_at = job_doc.get("updated_at")
        created_at = job_doc.get("created_at")

        # Calculate how long the job has been stale
        if updated_at:
            stale_duration = (now - updated_at).total_seconds() / 60
            timeout_threshold = STALE_JOB_THRESHOLD_MINUTES
        else:
            stale_duration = (now - created_at).total_seconds() / 60 if created_at else 0
            timeout_threshold = LEGACY_STALE_JOB_THRESHOLD_MINUTES

        # Mark job as failed
        cleanup_source = "service startup" if is_startup else "stale job monitor"
        await db[settings.mongodb.sync_jobs_collection].update_one(
            {"_id": job_id},
            {
                "$set": {
                    "status": SyncJobStatus.FAILED.value,
                    "error_message": f"Job stale - no progress updates for {stale_duration:.1f} minutes (threshold: {timeout_threshold} min, detected by {cleanup_source})",
                    "completed_at": now,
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

        logger.warning(
            "Cleaned up stale job",
            job_id=str(job_id),
            repository_id=str(repo_id) if repo_id else None,
            stale_duration_minutes=round(stale_duration, 1),
            had_updated_at=updated_at is not None,
        )

    if jobs_cleaned > 0:
        logger.warning(
            "Stale jobs cleanup completed",
            jobs_cleaned=jobs_cleaned,
            repos_reset=repos_reset,
            is_startup=is_startup,
        )

    return {
        "jobs_cleaned": jobs_cleaned,
        "repos_reset": repos_reset,
    }


async def stale_job_monitor() -> None:
    """Background task that monitors and cleans up stale jobs.

    Runs every STALE_JOB_CHECK_INTERVAL seconds to detect jobs
    that haven't had progress updates for STALE_JOB_THRESHOLD_MINUTES.
    """
    logger.info(
        "Starting stale job monitor",
        check_interval_seconds=STALE_JOB_CHECK_INTERVAL,
        stale_threshold_minutes=STALE_JOB_THRESHOLD_MINUTES,
    )

    while True:
        try:
            await asyncio.sleep(STALE_JOB_CHECK_INTERVAL)
            await cleanup_stale_jobs(is_startup=False)
        except asyncio.CancelledError:
            logger.info("Stale job monitor cancelled")
            break
        except Exception as e:
            logger.error("Error in stale job monitor", error=str(e), exc_info=True)
            # Continue running despite errors
            await asyncio.sleep(STALE_JOB_CHECK_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    global github_client, sync_manager, _stale_job_monitor_task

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
    cleanup_result = await cleanup_stale_jobs(is_startup=True)
    logger.info("Startup cleanup complete", **cleanup_result)

    # Start background stale job monitor
    _stale_job_monitor_task = asyncio.create_task(stale_job_monitor())

    # Initialize GitHub client and sync manager
    github_client = GitHubClient()
    sync_manager = SyncManager(github_client)

    yield

    # Shutdown
    logger.info("Shutting down GitHub Sync Service")

    # Cancel stale job monitor
    if _stale_job_monitor_task:
        _stale_job_monitor_task.cancel()
        try:
            await _stale_job_monitor_task
        except asyncio.CancelledError:
            pass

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
    now = datetime.utcnow()

    # Get pending and running jobs
    cursor = db[settings.mongodb.sync_jobs_collection].find(
        {"status": {"$in": [SyncJobStatus.PENDING.value, SyncJobStatus.RUNNING.value]}},
        sort=[("created_at", -1)],
    )

    jobs = []
    async for job_doc in cursor:
        created_at = job_doc.get("created_at")
        updated_at = job_doc.get("updated_at")

        # Calculate job age
        job_age_minutes = (now - created_at).total_seconds() / 60 if created_at else 0

        # Calculate time since last update
        if updated_at:
            since_last_update_minutes = (now - updated_at).total_seconds() / 60
            is_stale = since_last_update_minutes > STALE_JOB_THRESHOLD_MINUTES
        else:
            # Legacy job without updated_at - use created_at with longer threshold
            since_last_update_minutes = job_age_minutes
            is_stale = job_age_minutes > LEGACY_STALE_JOB_THRESHOLD_MINUTES

        jobs.append({
            "job_id": str(job_doc["_id"]),
            "repository_id": str(job_doc.get("repository_id", "")),
            "status": job_doc["status"],
            "created_at": created_at.isoformat() if created_at else None,
            "updated_at": updated_at.isoformat() if updated_at else None,
            "age_minutes": round(job_age_minutes, 1),
            "since_last_update_minutes": round(since_last_update_minutes, 1),
            "is_stale": is_stale,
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
        "legacy_stale_threshold_minutes": LEGACY_STALE_JOB_THRESHOLD_MINUTES,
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
