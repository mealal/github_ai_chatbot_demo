"""File model for MongoDB."""

from datetime import datetime
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field


class FileMetadata(BaseModel):
    """File metadata."""

    line_count: int = 0
    has_tests: bool = False
    imports: list[str] = Field(default_factory=list)
    encoding: str = "utf-8"


class File(BaseModel):
    """File document model."""

    id: Annotated[str, Field(alias="_id", default=None)]
    repository_id: str
    path: str  # Relative path in repository
    filename: str
    extension: str
    language: str
    size_bytes: int
    content_hash: str  # SHA-256 hash
    last_modified_at: datetime
    commit_sha: str
    chunk_ids: list[str] = Field(default_factory=list)
    metadata: FileMetadata = Field(default_factory=FileMetadata)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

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
        if data.get("chunk_ids"):
            data["chunk_ids"] = [ObjectId(cid) for cid in data["chunk_ids"]]
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "File":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        if doc.get("repository_id"):
            doc["repository_id"] = str(doc["repository_id"])
        if doc.get("chunk_ids"):
            doc["chunk_ids"] = [str(cid) for cid in doc["chunk_ids"]]
        return cls(**doc)
