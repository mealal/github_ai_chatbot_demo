"""Sync job model for MongoDB."""

from datetime import datetime
from enum import Enum
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field


class SyncJobStatus(str, Enum):
    """Sync job status enumeration."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SyncJobType(str, Enum):
    """Type of sync job."""

    FULL_SYNC = "full_sync"
    INCREMENTAL_SYNC = "incremental_sync"
    FILE_SYNC = "file_sync"


class SyncProgress(BaseModel):
    """Sync job progress tracking."""

    total_files: int = 0
    processed_files: int = 0
    failed_files: int = 0
    chunks_created: int = 0
    embeddings_generated: int = 0


class SyncJob(BaseModel):
    """Sync job document model."""

    id: Annotated[str, Field(alias="_id", default=None)]
    repository_id: str
    job_type: SyncJobType = SyncJobType.INCREMENTAL_SYNC
    status: SyncJobStatus = SyncJobStatus.PENDING
    priority: int = Field(5, ge=1, le=10)  # 1-10, higher = more priority
    started_at: datetime | None = None
    completed_at: datetime | None = None
    progress: SyncProgress = Field(default_factory=SyncProgress)
    error_message: str | None = None
    triggered_by: str  # user_id or "scheduler"
    commit_sha_start: str | None = None  # For incremental sync
    commit_sha_end: str | None = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime | None = None  # Last progress update timestamp for stale detection

    class Config:
        populate_by_name = True
        json_encoders = {ObjectId: str}

    def to_mongo(self) -> dict:
        """Convert to MongoDB document format."""
        data = self.model_dump(by_alias=True, exclude_none=True)
        if data.get("_id"):
            data["_id"] = ObjectId(data["_id"])
        if data.get("repository_id"):
            data["repository_id"] = ObjectId(data["repository_id"])
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "SyncJob":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        if doc.get("repository_id"):
            doc["repository_id"] = str(doc["repository_id"])
        return cls(**doc)

    def start(self) -> None:
        """Mark job as started."""
        self.status = SyncJobStatus.RUNNING
        self.started_at = datetime.utcnow()

    def complete(self) -> None:
        """Mark job as completed."""
        self.status = SyncJobStatus.COMPLETED
        self.completed_at = datetime.utcnow()

    def fail(self, error_message: str) -> None:
        """Mark job as failed."""
        self.status = SyncJobStatus.FAILED
        self.error_message = error_message
        self.completed_at = datetime.utcnow()

    def cancel(self) -> None:
        """Mark job as cancelled."""
        self.status = SyncJobStatus.CANCELLED
        self.completed_at = datetime.utcnow()

    @property
    def duration_seconds(self) -> float | None:
        """Get job duration in seconds."""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    @property
    def progress_percentage(self) -> float:
        """Get progress as percentage."""
        if self.progress.total_files == 0:
            return 0.0
        return (self.progress.processed_files / self.progress.total_files) * 100
