"""Health check router."""

from fastapi import APIRouter
from pydantic import BaseModel

from common.utils.database import get_mongo_database, RedisConnection
from common.utils.logging import get_logger

router = APIRouter()
logger = get_logger(__name__)


class HealthStatus(BaseModel):
    """Health status model."""

    status: str
    mongodb: str
    redis: str
    version: str = "0.1.0"


class ServiceHealth(BaseModel):
    """Individual service health."""

    name: str
    status: str
    latency_ms: float | None = None
    error: str | None = None


class DetailedHealth(BaseModel):
    """Detailed health with all service statuses."""

    status: str
    services: list[ServiceHealth]


@router.get("/health", response_model=HealthStatus)
async def health_check() -> HealthStatus:
    """Basic health check endpoint.

    Returns:
        Health status of core dependencies.
    """
    mongodb_status = "healthy"
    redis_status = "healthy"

    # Check MongoDB
    try:
        db = get_mongo_database()
        await db.command("ping")
    except Exception as e:
        logger.warning("MongoDB health check failed", error=str(e))
        mongodb_status = "unhealthy"

    # Check Redis
    try:
        redis_client = await RedisConnection.get_client()
        await redis_client.ping()
    except Exception as e:
        logger.warning("Redis health check failed", error=str(e))
        redis_status = "unhealthy"

    overall_status = "healthy" if mongodb_status == "healthy" and redis_status == "healthy" else "degraded"

    return HealthStatus(
        status=overall_status,
        mongodb=mongodb_status,
        redis=redis_status,
    )


@router.get("/health/live")
async def liveness_probe() -> dict:
    """Kubernetes liveness probe.

    Returns:
        Simple alive status.
    """
    return {"status": "alive"}


@router.get("/health/ready")
async def readiness_probe() -> dict:
    """Kubernetes readiness probe.

    Returns:
        Ready status based on dependency availability.
    """
    try:
        # Check MongoDB
        db = get_mongo_database()
        await db.command("ping")

        # Check Redis
        redis_client = await RedisConnection.get_client()
        await redis_client.ping()

        return {"status": "ready"}
    except Exception as e:
        logger.warning("Readiness check failed", error=str(e))
        return {"status": "not_ready", "error": str(e)}
