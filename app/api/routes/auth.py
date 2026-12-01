"""JWT authentication endpoints: login, refresh (with rotation + blacklist), logout, change-password."""

from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import require_authenticated_admin
from app.core.rate_limit import failed_login_limiter, get_client_ip
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.db.session import get_db
from app.models import AdminUser, RefreshToken
from app.schemas.auth import (
    ChangePasswordRequest,
    ChangePasswordResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    TokenPairResponse,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _ensure_aware_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


@router.post("/login/", response_model=TokenPairResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = get_client_ip(request)
    if failed_login_limiter.is_blocked(client_ip, payload.username):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
        )

    user = db.scalar(select(AdminUser).where(AdminUser.username == payload.username))
    # Always verify against a real or dummy hash to prevent username enumeration via timing.
    hash_to_check = user.password_hash if user else DUMMY_HASH
    password_ok = verify_password(payload.password, hash_to_check)

    if not user or not user.is_active or not password_ok:
        failed_login_limiter.record_failure(client_ip, payload.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No active account found with the given credentials",
        )

    access = create_access_token(user.id, user.username)
    refresh, jti, expires_at = create_refresh_token(user.id, user.username)
    db.add(
        RefreshToken(
            jti=jti,
            user_id=user.id,
            expires_at=expires_at,
            is_blacklisted=False,
        )
    )
    db.commit()
    return TokenPairResponse(access=access, refresh=refresh)


@router.post("/refresh/", response_model=TokenPairResponse)
def refresh_tokens(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        claims = decode_token(payload.refresh, expected_type="refresh")
        jti = str(claims["jti"])
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is invalid or expired",
        )

    token_row = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if not token_row or token_row.is_blacklisted:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is blacklisted",
        )

    if _ensure_aware_utc(token_row.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is invalid or expired",
        )

    user = db.get(AdminUser, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    # Rotate refresh token: blacklist old jti and store the newly issued one.
    token_row.is_blacklisted = True
    new_access = create_access_token(user.id, user.username)
    new_refresh, new_jti, new_expires_at = create_refresh_token(user.id, user.username)
    db.add(
        RefreshToken(
            jti=new_jti,
            user_id=user.id,
            expires_at=new_expires_at,
            is_blacklisted=False,
        )
    )
    db.commit()
    return TokenPairResponse(access=new_access, refresh=new_refresh)


@router.post("/logout/", response_model=LogoutResponse)
def logout(payload: LogoutRequest | None = None, db: Session = Depends(get_db)):
    refresh_token = payload.refresh if payload else None
    if not refresh_token:
        return LogoutResponse(status="logged_out")

    try:
        claims = decode_token(refresh_token, expected_type="refresh")
        jti = str(claims["jti"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Invalid or expired token"},
        )

    token_row = db.scalar(select(RefreshToken).where(RefreshToken.jti == jti))
    if not token_row or token_row.is_blacklisted:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Invalid or expired token"},
        )

    token_row.is_blacklisted = True
    db.commit()
    return LogoutResponse(status="logged_out")


@router.post("/change-password/", response_model=ChangePasswordResponse)
def change_password(
    payload: ChangePasswordRequest,
    user: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Current password is incorrect."},
        )

    errors = validate_password_strength(
        payload.new_password,
        username=user.username,
        min_length=8,
    )
    if errors:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": " ".join(errors)},
        )

    user.password_hash = hash_password(payload.new_password)
    db.add(user)
    db.commit()
    return ChangePasswordResponse(status="password_updated")
