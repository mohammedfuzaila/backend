"""Schemas and serializer for ContactMessage including honeypot `website` field."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ContactCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: EmailStr
    subject: str = Field(..., min_length=1, max_length=300)
    message: str = Field(..., min_length=1)
    website: str | None = None


class ContactPatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    message: str | None = Field(default=None, min_length=1)
    is_read: bool | None = None


class ContactMessageSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    subject: str
    message: str
    is_read: bool
    created_at: datetime


def serialize_contact(obj: Any) -> dict[str, Any]:
    data = ContactMessageSchema.model_validate(obj).model_dump(mode="json")
    if obj.created_at and obj.created_at.tzinfo is None:
        data["created_at"] = obj.created_at.replace(tzinfo=timezone.utc).isoformat()
    return data
