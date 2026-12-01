"""Abstract media storage interface so PostgreSQL storage can be swapped for R2/S3 in one module."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote


@dataclass(slots=True)
class StoredMedia:
    """Stored media payload retrieved from storage backend."""

    name: str
    content: bytes
    content_type: str
    created_at: datetime | None = None


class MediaStorage(ABC):
    """Storage interface for uploaded portfolio assets (images, PDFs, videos)."""

    @abstractmethod
    def save(self, name: str, content: bytes, content_type: str) -> str:
        """Persist bytes under `name` (or unique variant) and return stored key."""

    @abstractmethod
    def get(self, name: str) -> StoredMedia | None:
        """Retrieve stored media by key, or None if missing."""

    @abstractmethod
    def delete(self, name: str) -> None:
        """Remove media object by key if present."""

    def url(self, name: str, base_url: str = "") -> str:
        """Return canonical /api/media/{name} URL (absolute when base_url is given)."""
        rel = f"/api/media/{quote(name.lstrip('/'))}"
        if base_url:
            return f"{base_url.rstrip('/')}{rel}"
        return rel
