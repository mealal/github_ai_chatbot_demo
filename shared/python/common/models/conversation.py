"""Conversation and message models for MongoDB."""

from datetime import datetime
from enum import Enum
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field


class MessageRole(str, Enum):
    """Message role enumeration."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class Citation(BaseModel):
    """Citation for a code reference in a message."""

    chunk_id: str
    file_path: str
    repository: str
    start_line: int
    end_line: int
    relevance_score: float
    snippet: str | None = None


class Message(BaseModel):
    """Chat message model."""

    id: str = Field(default_factory=lambda: str(ObjectId()))
    role: MessageRole
    content: str
    citations: list[Citation] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    tokens_used: int | None = None


class ConversationContext(BaseModel):
    """Context settings for a conversation."""

    repositories: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    max_results: int = 5


class Conversation(BaseModel):
    """Conversation document model."""

    id: Annotated[str, Field(alias="_id", default=None)]
    user_id: str
    session_id: str
    title: str | None = None  # Auto-generated from first message
    messages: list[Message] = Field(default_factory=list)
    context: ConversationContext = Field(default_factory=ConversationContext)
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
        if data.get("user_id"):
            data["user_id"] = ObjectId(data["user_id"])
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "Conversation":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        if doc.get("user_id"):
            doc["user_id"] = str(doc["user_id"])
        return cls(**doc)

    def add_message(self, role: MessageRole, content: str, citations: list[Citation] | None = None) -> Message:
        """Add a new message to the conversation."""
        message = Message(
            role=role,
            content=content,
            citations=citations or []
        )
        self.messages.append(message)
        self.updated_at = datetime.utcnow()

        # Auto-generate title from first user message
        if self.title is None and role == MessageRole.USER:
            self.title = content[:50] + "..." if len(content) > 50 else content

        return message
