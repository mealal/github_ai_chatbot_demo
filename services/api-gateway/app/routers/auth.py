"""Authentication router for user registration, login, and API key management."""

from datetime import datetime
from typing import Annotated

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field

from common.config import get_settings
from common.models.user import User, UserRole
from common.utils.database import get_mongo_database
from common.utils.hashing import hash_password, verify_password, generate_api_key

from app.dependencies.auth import (
    create_access_token,
    create_refresh_token,
    get_current_active_user,
)

router = APIRouter()
settings = get_settings()


# Request/Response models
class UserRegisterRequest(BaseModel):
    """User registration request."""

    email: EmailStr
    name: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=8, max_length=100)


class UserLoginRequest(BaseModel):
    """User login request."""

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Token response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""

    refresh_token: str


class UserResponse(BaseModel):
    """User response (public fields only)."""

    id: str
    email: str
    name: str
    role: str
    created_at: datetime


class APIKeyCreateRequest(BaseModel):
    """API key creation request."""

    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(default=["read"])


class APIKeyResponse(BaseModel):
    """API key response (shown once on creation)."""

    key_id: str
    name: str
    key: str  # Full key, only shown once
    prefix: str
    scopes: list[str]
    created_at: datetime


class APIKeyListItem(BaseModel):
    """API key list item (without full key)."""

    key_id: str
    name: str
    prefix: str
    scopes: list[str]
    created_at: datetime
    last_used_at: datetime | None
    is_active: bool


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(request: UserRegisterRequest) -> UserResponse:
    """Register a new user.

    Args:
        request: User registration data.

    Returns:
        Created user information.

    Raises:
        HTTPException: If email already exists.
    """
    db = get_mongo_database()

    # Check if email already exists
    existing = await db[settings.mongodb.users_collection].find_one({"email": request.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    # Create user
    user = User(
        _id=str(ObjectId()),
        email=request.email,
        name=request.name,
        password_hash=hash_password(request.password),
        role=UserRole.USER,
    )

    await db[settings.mongodb.users_collection].insert_one(user.to_mongo())

    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        role=user.role.value,
        created_at=user.created_at,
    )


@router.post("/login", response_model=TokenResponse)
async def login(request: UserLoginRequest) -> TokenResponse:
    """Authenticate user and return tokens.

    Args:
        request: Login credentials.

    Returns:
        Access and refresh tokens.

    Raises:
        HTTPException: If credentials are invalid.
    """
    db = get_mongo_database()

    # Find user by email
    user_doc = await db[settings.mongodb.users_collection].find_one({"email": request.email})
    if not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user = User.from_mongo(user_doc)

    # Verify password
    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    # Check if user is active
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    # Create tokens
    token_data = {"sub": user.id, "email": user.email, "role": user.role.value}
    access_token = create_access_token(token_data)
    refresh_token = create_refresh_token(token_data)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.jwt.access_token_expire_minutes * 60,
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(request: RefreshTokenRequest) -> TokenResponse:
    """Refresh access token using refresh token.

    Args:
        request: Refresh token.

    Returns:
        New access and refresh tokens.

    Raises:
        HTTPException: If refresh token is invalid.
    """
    from jose import JWTError, jwt

    try:
        payload = jwt.decode(
            request.refresh_token,
            settings.jwt.secret_key,
            algorithms=[settings.jwt.algorithm],
        )

        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        # Verify user still exists and is active
        db = get_mongo_database()
        user_doc = await db[settings.mongodb.users_collection].find_one({"_id": ObjectId(user_id)})
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        user = User.from_mongo(user_doc)
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled",
            )

        # Create new tokens
        token_data = {"sub": user.id, "email": user.email, "role": user.role.value}
        access_token = create_access_token(token_data)
        new_refresh_token = create_refresh_token(token_data)

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_refresh_token,
            expires_in=settings.jwt.access_token_expire_minutes * 60,
        )

    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> UserResponse:
    """Get current user information.

    Args:
        current_user: Current authenticated user.

    Returns:
        User information.
    """
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        role=current_user.role.value,
        created_at=current_user.created_at,
    )


@router.post("/api-keys", response_model=APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    request: APIKeyCreateRequest,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> APIKeyResponse:
    """Create a new API key.

    Args:
        request: API key creation data.
        current_user: Current authenticated user.

    Returns:
        Created API key (full key shown only once).
    """
    # Generate API key
    full_key, key_hash, prefix = generate_api_key()

    # Add to user's API keys
    api_key = current_user.add_api_key(
        name=request.name,
        key_hash=key_hash,
        prefix=prefix,
        scopes=request.scopes,
    )

    # Update in database
    db = get_mongo_database()
    await db[settings.mongodb.users_collection].update_one(
        {"_id": current_user.id},
        {"$push": {"api_keys": api_key.model_dump()}},
    )

    return APIKeyResponse(
        key_id=api_key.key_id,
        name=api_key.name,
        key=full_key,  # Only shown once!
        prefix=prefix,
        scopes=api_key.scopes,
        created_at=api_key.created_at,
    )


@router.get("/api-keys", response_model=list[APIKeyListItem])
async def list_api_keys(
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> list[APIKeyListItem]:
    """List all API keys for current user.

    Args:
        current_user: Current authenticated user.

    Returns:
        List of API keys (without full keys).
    """
    return [
        APIKeyListItem(
            key_id=key.key_id,
            name=key.name,
            prefix=key.prefix,
            scopes=key.scopes,
            created_at=key.created_at,
            last_used_at=key.last_used_at,
            is_active=key.is_active,
        )
        for key in current_user.api_keys
    ]


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: str,
    current_user: Annotated[User, Depends(get_current_active_user)],
) -> None:
    """Revoke an API key.

    Args:
        key_id: API key ID to revoke.
        current_user: Current authenticated user.

    Raises:
        HTTPException: If API key not found.
    """
    # Find and revoke the key
    key_found = current_user.revoke_api_key(key_id)
    if not key_found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    # Update in database
    db = get_mongo_database()
    await db[settings.mongodb.users_collection].update_one(
        {"_id": current_user.id, "api_keys.key_id": key_id},
        {"$set": {"api_keys.$.is_active": False}},
    )
