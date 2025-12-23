"""Repository model for MongoDB."""

from datetime import datetime
from enum import Enum
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field


class RepositorySyncStatus(str, Enum):
    """Repository sync status enumeration."""

    NOT_SYNCED = "not_synced"  # Discovered but never synced
    PENDING = "pending"        # Sync job created, waiting to start
    SYNCING = "syncing"        # Sync in progress
    COMPLETED = "completed"    # Sync completed successfully
    FAILED = "failed"          # Sync failed


class RepositoryMetadata(BaseModel):
    """Repository metadata."""

    license: str | None = None
    size_kb: int = 0
    is_fork: bool = False
    open_issues_count: int = 0
    watchers_count: int = 0


class Repository(BaseModel):
    """Repository document model."""

    id: Annotated[str, Field(alias="_id", default=None)]
    github_id: int
    name: str
    full_name: str  # e.g., "epicgames/UnrealEngine"
    description: str | None = None
    url: str
    clone_url: str
    default_branch: str = "main"
    languages: list[str] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    stars: int = 0
    forks: int = 0
    last_sync_at: datetime | None = None
    last_commit_sha: str | None = None
    sync_status: RepositorySyncStatus = RepositorySyncStatus.NOT_SYNCED
    file_count: int = 0
    chunk_count: int = 0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    metadata: RepositoryMetadata = Field(default_factory=RepositoryMetadata)

    class Config:
        populate_by_name = True
        json_encoders = {ObjectId: str}

    def to_mongo(self) -> dict:
        """Convert to MongoDB document format."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        if data.get("_id"):
            data["_id"] = ObjectId(data["_id"])
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "Repository":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        return cls(**doc)
