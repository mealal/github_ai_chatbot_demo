"""Database connection utilities for MongoDB and Redis."""

from functools import lru_cache
from typing import AsyncGenerator

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
import redis.asyncio as redis

from common.config import get_settings


class MongoDBConnection:
    """MongoDB connection manager using Motor (async driver)."""

    _client: AsyncIOMotorClient | None = None
    _database: AsyncIOMotorDatabase | None = None

    @classmethod
    def get_client(cls) -> AsyncIOMotorClient:
        """Get MongoDB client instance."""
        if cls._client is None:
            settings = get_settings()
            cls._client = AsyncIOMotorClient(
                str(settings.mongodb.uri),
                maxPoolSize=50,
                minPoolSize=10,
            )
        return cls._client

    @classmethod
    def get_database(cls) -> AsyncIOMotorDatabase:
        """Get MongoDB database instance."""
        if cls._database is None:
            settings = get_settings()
            client = cls.get_client()
            cls._database = client[settings.mongodb.database]
        return cls._database

    @classmethod
    async def close(cls) -> None:
        """Close MongoDB connection."""
        if cls._client is not None:
            cls._client.close()
            cls._client = None
            cls._database = None


class RedisConnection:
    """Redis connection manager."""

    _client: redis.Redis | None = None

    @classmethod
    async def get_client(cls) -> redis.Redis:
        """Get Redis client instance."""
        if cls._client is None:
            settings = get_settings()
            cls._client = redis.from_url(
                str(settings.redis.url),
                password=settings.redis.password,
                encoding="utf-8",
                decode_responses=True,
            )
        return cls._client

    @classmethod
    async def close(cls) -> None:
        """Close Redis connection."""
        if cls._client is not None:
            await cls._client.close()
            cls._client = None


def get_mongo_client() -> AsyncIOMotorClient:
    """Get MongoDB client (convenience function)."""
    return MongoDBConnection.get_client()


def get_mongo_database() -> AsyncIOMotorDatabase:
    """Get MongoDB database (convenience function)."""
    return MongoDBConnection.get_database()


async def get_redis_client() -> redis.Redis:
    """Get Redis client (convenience function)."""
    return await RedisConnection.get_client()


async def get_mongo_db() -> AsyncGenerator[AsyncIOMotorDatabase, None]:
    """Dependency for FastAPI to get MongoDB database.

    Usage:
        @app.get("/items")
        async def get_items(db: AsyncIOMotorDatabase = Depends(get_mongo_db)):
            ...
    """
    yield MongoDBConnection.get_database()


async def get_redis() -> AsyncGenerator[redis.Redis, None]:
    """Dependency for FastAPI to get Redis client.

    Usage:
        @app.get("/cache")
        async def get_cache(redis: redis.Redis = Depends(get_redis)):
            ...
    """
    client = await RedisConnection.get_client()
    yield client
