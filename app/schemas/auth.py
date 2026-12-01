"""Authentication Pydantic schemas."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class TokenPairResponse(BaseModel):
    access: str
    refresh: str


class RefreshRequest(BaseModel):
    refresh: str = Field(..., min_length=1)


class LogoutRequest(BaseModel):
    refresh: str | None = None


class LogoutResponse(BaseModel):
    status: str = "logged_out"


class ChangePasswordRequest(BaseModel):
    current_password: str = ""
    new_password: str = ""


class ChangePasswordResponse(BaseModel):
    status: str = "password_updated"
