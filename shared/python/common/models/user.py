"""User and API key models for MongoDB."""

from datetime import datetime
from enum import Enum
from typing import Annotated

from bson import ObjectId
from pydantic import BaseModel, Field, EmailStr


class UserRole(str, Enum):
    """User role enumeration."""

    USER = "user"
    ADMIN = "admin"


class APIKey(BaseModel):
    """API key model."""

    key_id: str = Field(default_factory=lambda: str(ObjectId()))
    name: str
    key_hash: str  # Hashed API key
    prefix: str  # First 8 chars for identification (e.g., "egcs_xxx")
    scopes: list[str] = Field(default_factory=lambda: ["read"])
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    is_active: bool = True


class UserPreferences(BaseModel):
    """User preferences."""

    default_repositories: list[str] = Field(default_factory=list)
    default_languages: list[str] = Field(default_factory=list)
    theme: str = "dark"
    results_per_page: int = 10


class UserUsage(BaseModel):
    """User usage statistics."""

    queries_today: int = 0
    queries_month: int = 0
    last_query_at: datetime | None = None
    total_queries: int = 0


class User(BaseModel):
    """User document model."""

    id: Annotated[str, Field(alias="_id", default=None)]
    email: EmailStr
    name: str
    password_hash: str
    role: UserRole = UserRole.USER
    api_keys: list[APIKey] = Field(default_factory=list)
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    usage: UserUsage = Field(default_factory=UserUsage)
    is_active: bool = True
    email_verified: bool = False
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
        return data

    @classmethod
    def from_mongo(cls, doc: dict) -> "User":
        """Create from MongoDB document."""
        if doc.get("_id"):
            doc["_id"] = str(doc["_id"])
        return cls(**doc)

    def add_api_key(self, name: str, key_hash: str, prefix: str, scopes: list[str] | None = None) -> APIKey:
        """Add a new API key."""
        api_key = APIKey(
            name=name,
            key_hash=key_hash,
            prefix=prefix,
            scopes=scopes or ["read"]
        )
        self.api_keys.append(api_key)
        self.updated_at = datetime.utcnow()
        return api_key

    def revoke_api_key(self, key_id: str) -> bool:
        """Revoke an API key by ID."""
        for key in self.api_keys:
            if key.key_id == key_id:
                key.is_active = False
                self.updated_at = datetime.utcnow()
                return True
        return False
