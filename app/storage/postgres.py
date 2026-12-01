"""PostgreSQL LargeBinary implementation of MediaStorage."""

import mimetypes
import os
import posixpath
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MediaFile
from app.storage.base import MediaStorage, StoredMedia


def build_storage_name(prefix: str, filename: str) -> str:
    """Sanitize uploaded filename and place under folder prefix matching Django upload_to."""
    base = os.path.basename(filename or "upload.bin").replace("\\", "/")
    stem, ext = os.path.splitext(base)
    safe_stem = "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in stem).strip("_") or "file"
    clean_prefix = prefix.strip("/")
    return posixpath.join(clean_prefix, f"{safe_stem}{ext.lower()}")


class PostgresMediaStorage(MediaStorage):
    """Stores media blobs in PostgreSQL `media_files` table via SQLAlchemy."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _unique_name(self, name: str) -> str:
        normalized = name.lstrip("/")
        existing = self.db.scalar(select(MediaFile.id).where(MediaFile.name == normalized))
        if not existing:
            return normalized
        stem, ext = posixpath.splitext(normalized)
        return f"{stem}_{uuid.uuid4().hex[:7]}{ext}"

    def save(self, name: str, content: bytes, content_type: str) -> str:
        stored_name = self._unique_name(name)
        resolved_ct = (
            content_type
            or mimetypes.guess_type(stored_name)[0]
            or "application/octet-stream"
        )
        media = MediaFile(name=stored_name, content=content, content_type=resolved_ct)
        self.db.add(media)
        self.db.flush()
        return stored_name

    def get(self, name: str) -> StoredMedia | None:
        normalized = name.lstrip("/")
        row = self.db.scalar(select(MediaFile).where(MediaFile.name == normalized))
        if not row:
            return None
        return StoredMedia(
            name=row.name,
            content=bytes(row.content),
            content_type=row.content_type,
            created_at=row.created_at,
        )

    def delete(self, name: str) -> None:
        if not name:
            return
        normalized = name.lstrip("/")
        # If stored value is a full URL like http://host/api/media/foo/bar.png, strip prefix
        if "/api/media/" in normalized:
            normalized = normalized.split("/api/media/", 1)[1]
        row = self.db.scalar(select(MediaFile).where(MediaFile.name == normalized))
        if row:
            self.db.delete(row)
            self.db.flush()
