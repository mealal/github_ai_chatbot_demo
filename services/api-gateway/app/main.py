"""API Gateway main application."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from common.config import get_settings
from common.utils.logging import setup_logging, get_logger
from common.utils.database import MongoDBConnection, RedisConnection

from app.routers import auth, repositories, search, chat, health
from app.middleware.request_id import RequestIDMiddleware
from app.middleware.logging import LoggingMiddleware

settings = get_settings()
logger = get_logger(__name__)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    # Startup
    setup_logging(
        service_name="api-gateway",
        log_level=settings.service.log_level,
        json_format=not settings.service.debug,
    )
    logger.info("Starting API Gateway", port=settings.service.port)

    # Initialize connections
    MongoDBConnection.get_client()
    await RedisConnection.get_client()

    yield

    # Shutdown
    logger.info("Shutting down API Gateway")
    await MongoDBConnection.close()
    await RedisConnection.close()


app = FastAPI(
    title="AI Search API Gateway",
    description="API Gateway for Epic Games Code Search Chatbot",
    version="0.1.0",
    lifespan=lifespan,
)

# Rate limiting
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Handle rate limit exceeded errors."""
    return JSONResponse(
        status_code=429,
        content={
            "error": "rate_limit_exceeded",
            "message": "Too many requests. Please try again later.",
            "retry_after": exc.detail,
        },
    )


# Middleware (order matters - first added is last executed)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(health.router, tags=["Health"])
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(repositories.router, prefix="/api/v1/repositories", tags=["Repositories"])
app.include_router(search.router, prefix="/api/v1/search", tags=["Search"])
app.include_router(chat.router, prefix="/api/v1/chat", tags=["Chat"])


@app.get("/")
async def root() -> dict:
    """Root endpoint."""
    return {
        "service": "API Gateway",
        "version": "0.1.0",
        "docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.service.host,
        port=settings.service.port,
        reload=settings.service.debug,
    )
