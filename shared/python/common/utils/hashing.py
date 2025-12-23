"""Hashing utilities for content and passwords."""

import hashlib
import secrets
import bcrypt


def hash_content(content: str) -> str:
    """Generate SHA-256 hash of content.

    Args:
        content: String content to hash.

    Returns:
        Hexadecimal SHA-256 hash string.
    """
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    """Hash a password using bcrypt.

    Args:
        password: Plain text password.

    Returns:
        Hashed password string.
    """
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash.

    Args:
        plain_password: Plain text password to verify.
        hashed_password: Hashed password to compare against.

    Returns:
        True if password matches, False otherwise.
    """
    try:
        password_bytes = plain_password.encode("utf-8")
        hashed_bytes = hashed_password.encode("utf-8")
        return bcrypt.checkpw(password_bytes, hashed_bytes)
    except Exception:
        return False


def generate_api_key() -> tuple[str, str, str]:
    """Generate a new API key.

    Returns:
        Tuple of (full_key, key_hash, prefix).
        The full_key should be shown to user once, key_hash stored in DB.
    """
    # Generate 32 random bytes = 256 bits of entropy
    random_bytes = secrets.token_bytes(32)
    key_suffix = secrets.token_urlsafe(32)

    # Create the full key with prefix
    prefix = "egcs"  # Epic Games Code Search
    full_key = f"{prefix}_{key_suffix}"

    # Hash the full key for storage
    key_hash = hashlib.sha256(full_key.encode()).hexdigest()

    # Return prefix for display (first 8 chars after prefix_)
    display_prefix = f"{prefix}_{key_suffix[:8]}"

    return full_key, key_hash, display_prefix
