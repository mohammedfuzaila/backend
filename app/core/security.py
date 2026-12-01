"""Password hashing (Argon2 via pwdlib), password strength validation, and PyJWT helpers."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hasher = PasswordHash.recommended()

# Precomputed dummy hash to equalize verification timing when username does not exist.
DUMMY_HASH = password_hasher.hash("dummy-timing-equalization-password-never-used")

WEAK_PASSWORDS = frozenset(
    {
        "password",
        "password123",
        "password1234",
        "admin",
        "admin123",
        "admin123456",
        "admin@123",
        "admin@fuzail2025",
        "123456",
        "12345678",
        "123456789",
        "1234567890",
        "123456789012",
        "qwerty",
        "qwerty123456",
        "letmein",
        "welcome",
        "welcome12345",
        "changeme",
        "changeme1234",
        "default",
        "test12345678",
    }
)


def hash_password(plain_password: str) -> str:
    """Hash a password using Argon2."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    try:
        return password_hasher.verify(plain_password, stored_hash)
    except Exception:
        return False


def validate_password_strength(
    password: str, *, username: str | None = None, min_length: int = 8
) -> list[str]:
    """Validate password length, diversity, and against common weak values."""
    errors: list[str] = []
    if len(password) < min_length:
        errors.append(f"This password is too short. It must contain at least {min_length} characters.")
    if password.isdigit():
        errors.append("This password is entirely numeric.")
    if len(set(password)) <= 2 and len(password) > 0:
        errors.append("This password is too simple and repetitive.")
    lowered = password.strip().lower()
    if lowered in WEAK_PASSWORDS:
        errors.append("This password is too common.")
    if username and len(username.strip()) >= 3 and username.strip().lower() in lowered:
        errors.append("The password is too similar to the username.")
    return errors


def create_access_token(user_id: int, username: str) -> str:
    """Create a 24-hour HS256 JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "token_type": "access",
        "sub": str(user_id),
        "user_id": user_id,
        "username": username,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.ACCESS_TOKEN_EXPIRE_HOURS)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def create_refresh_token(user_id: int, username: str) -> tuple[str, str, datetime]:
    """Create a 7-day HS256 JWT refresh token and return (encoded, jti, expires_at)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    jti = uuid.uuid4().hex
    payload = {
        "token_type": "refresh",
        "sub": str(user_id),
        "user_id": user_id,
        "username": username,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
    return encoded, jti, expires_at


def decode_token(token: str, expected_type: str | None = None) -> dict[str, Any]:
    """Decode and validate an HS256 JWT token."""
    settings = get_settings()
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    if expected_type and payload.get("token_type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload
