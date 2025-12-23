"""Code chunk model for MongoDB with vector embeddings."""

from datetime import datetime
from enum import Enum
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field


class ChunkType(str, Enum):
    """Type of code chunk."""

    FUNCTION = "function"
    CLASS = "class"
    MODULE = "module"
    BLOCK = "block"
    COMMENT = "comment"
    IMPORT = "import"


class ChunkMetadata(BaseModel):
    """Metadata for a code chunk."""

    file_path: str
    repository_name: str
    signature: str | None = None
    docstring: str | None = None
    dependencies: list[str] = Field(default_factory=list)
    complexity_score: float | None = None
    parent_name: str | None = None  # For nested functions/classes


class CodeChunk(BaseModel):
    """Code chunk document model with vector embedding."""

    id: Annotated[str, Field(alias="_id", default=None)]
    file_id: str
    repository_id: str
    chunk_type: ChunkType
    name: str | None = None  # Function/class name if applicable
    content: str
    content_hash: str  # SHA-256 hash for deduplication
    start_line: int
    end_line: int
    language: str
    embedding: list[float] | None = None  # 1024 dimensions for voyage-code-3
    metadata: ChunkMetadata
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
        if data.get("file_id"):
            data["file_id"] = ObjectId(data["file_id"])
        if data.get("repository_id"):
            data["repository_id"] = ObjectId(data["repository_id"])
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "CodeChunk":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        if doc.get("file_id"):
            doc["file_id"] = str(doc["file_id"])
        if doc.get("repository_id"):
            doc["repository_id"] = str(doc["repository_id"])
        return cls(**doc)

    @property
    def has_embedding(self) -> bool:
        """Check if chunk has embedding."""
        return self.embedding is not None and len(self.embedding) > 0
