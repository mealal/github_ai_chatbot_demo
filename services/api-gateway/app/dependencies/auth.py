"""Authentication dependencies for FastAPI."""

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Annotated

from bson import ObjectId
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, APIKeyHeader
from jose import JWTError, jwt

from common.config import get_settings
from common.models.user import User, UserRole
from common.utils.database import get_mongo_database

settings = get_settings()

# Security schemes
bearer_scheme = HTTPBearer(auto_error=False)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Create a JWT access token.

    Args:
        data: Data to encode in the token.
        expires_delta: Optional expiration time delta.

    Returns:
        Encoded JWT token string.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.jwt.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.jwt.secret_key, algorithm=settings.jwt.algorithm)


def create_refresh_token(data: dict) -> str:
    """Create a JWT refresh token.

    Args:
        data: Data to encode in the token.

    Returns:
        Encoded JWT refresh token string.
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.jwt.refresh_token_expire_days)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.jwt.secret_key, algorithm=settings.jwt.algorithm)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
    api_key: Annotated[str | None, Depends(api_key_header)] = None,
) -> User:
    """Get current authenticated user from JWT token or API key.

    Args:
        request: FastAPI request object.
        credentials: JWT bearer credentials.
        api_key: API key from header.

    Returns:
        Authenticated User object.

    Raises:
        HTTPException: If authentication fails.
    """
    db = get_mongo_database()

    # Try JWT token first
    if credentials:
        try:
            payload = jwt.decode(
                credentials.credentials,
                settings.jwt.secret_key,
                algorithms=[settings.jwt.algorithm],
            )
            user_id: str = payload.get("sub")
            token_type: str = payload.get("type")

            if user_id is None or token_type != "access":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            # Fetch user from database (convert string ID to ObjectId)
            user_doc = await db[settings.mongodb.users_collection].find_one({"_id": ObjectId(user_id)})
            if user_doc is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            user = User.from_mongo(user_doc)
            request.state.user_id = user.id
            return user

        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate token",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Try API key
    if api_key:
        # Hash the API key for lookup
        key_hash = hashlib.sha256(api_key.encode()).hexdigest()

        # Find user with matching API key
        user_doc = await db[settings.mongodb.users_collection].find_one(
            {
                "api_keys": {
                    "$elemMatch": {
                        "key_hash": key_hash,
                        "is_active": True,
                    }
                }
            }
        )

        if user_doc is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
            )

        user = User.from_mongo(user_doc)

        # Update last used timestamp for the API key
        await db[settings.mongodb.users_collection].update_one(
            {"_id": user_doc["_id"], "api_keys.key_hash": key_hash},
            {"$set": {"api_keys.$.last_used_at": datetime.utcnow()}},
        )

        request.state.user_id = user.id
        return user

    # No authentication provided
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Get current active user.

    Args:
        current_user: Current authenticated user.

    Returns:
        Active User object.

    Raises:
        HTTPException: If user is inactive.
    """
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )
    return current_user


async def get_api_key_user(
    api_key: Annotated[str, Depends(api_key_header)],
) -> User:
    """Get user from API key only (no JWT).

    Args:
        api_key: API key from header.

    Returns:
        Authenticated User object.

    Raises:
        HTTPException: If API key is invalid.
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required",
        )

    db = get_mongo_database()
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()

    user_doc = await db[settings.mongodb.users_collection].find_one(
        {
            "api_keys": {
                "$elemMatch": {
                    "key_hash": key_hash,
                    "is_active": True,
                }
            }
        }
    )

    if user_doc is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )

    return User.from_mongo(user_doc)


async def require_admin(
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> User:
    """Require admin role.

    Args:
        current_user: Current authenticated user.

    Returns:
        Admin User object.

    Raises:
        HTTPException: If user is not an admin.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user
