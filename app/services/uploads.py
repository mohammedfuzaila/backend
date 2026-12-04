"""Shared multipart/JSON payload parsing and upload file validation."""

import json
import os
from typing import Any

from fastapi import HTTPException, Request, UploadFile, status

from app.storage.base import MediaStorage
from app.storage.postgres import build_storage_name

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
PDF_EXTS = {".pdf"}
VIDEO_EXTS = {".mp4", ".webm"}

JSON_LIST_FIELDS = {
    "impact_metrics",
    "highlight_tags",
    "differentiators",
    "stats",
    "achievements",
    "languages",
    "highlights",
    "tech_tags",
    "tags",
    "features",
}

JSON_DICT_FIELDS = {"section_content"}

BOOL_FIELDS = {
    "show_open_to_work",
    "is_active",
    "is_featured",
    "is_published",
    "show_hero",
    "show_about",
    "show_skills",
    "show_projects",
    "show_experience",
    "show_education",
    "show_services",
    "show_certificates",
    "show_testimonials",
    "show_blog",
    "show_contact",
    "maintenance_mode",
}

INT_FIELDS = {
    "projects_count",
    "clients_count",
    "years_experience",
    "satisfaction_rate",
    "level",
    "order",
    "rating",
    "read_time",
}


def _coerce_form_value(key: str, raw: str) -> Any:
    if key in BOOL_FIELDS:
        low = raw.strip().lower()
        if low in {"true", "1", "yes", "on"}:
            return True
        if low in {"false", "0", "no", "off"}:
            return False
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={key: ["Must be a valid boolean."]},
        )
    if key in INT_FIELDS:
        try:
            return int(raw)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={key: ["A valid integer is required."]},
            ) from exc
    if key in JSON_LIST_FIELDS:
        if raw.strip() == "":
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={key: ["Value must be valid JSON."]},
            ) from exc
        if not isinstance(parsed, list):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={key: ["Expected a JSON list."]},
            )
        return parsed
    if key in JSON_DICT_FIELDS:
        if raw.strip() == "":
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={key: ["Value must be valid JSON."]},
            ) from exc
        if not isinstance(parsed, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={key: ["Expected a JSON object."]},
            )
        return parsed
    return raw


async def parse_flexible_payload(
    request: Request,
    file_fields: set[str] | None = None,
) -> tuple[dict[str, Any], dict[str, UploadFile]]:
    """Parse JSON or multipart/form-data payload uniformly into (data, uploads)."""
    file_keys = file_fields or set()
    content_type = (request.headers.get("content-type") or "").lower()

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        data: dict[str, Any] = {}
        uploads: dict[str, UploadFile] = {}
        for key, value in form.multi_items():
            # UploadFile instances represent uploaded files
            if hasattr(value, "filename") and hasattr(value, "read"):
                if key in file_keys and value.filename:
                    uploads[key] = value
                continue
            if key in file_keys:
                # Ignore string URL/placeholder sent when existing image is unchanged; explicit "" clears?
                # Keep empty string only if caller explicitly clears or omit string URL echo
                if value == "":
                    data[key] = None
                continue
            data[key] = _coerce_form_value(key, str(value))
        return data, uploads

    raw_bytes = await request.body()
    if not raw_bytes:
        return {}, {}
    try:
        parsed = json.loads(raw_bytes)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload.",
        ) from exc
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expected a JSON object.",
        )
    # Remove file fields if frontend echoed a string URL in JSON mode unless explicitly cleared with None
    for fk in list(file_keys):
        if fk in parsed and isinstance(parsed[fk], str):
            if parsed[fk] == "":
                parsed[fk] = None
            else:
                parsed.pop(fk)
    return parsed, {}


async def validate_and_save_upload(
    field_name: str,
    upload: UploadFile,
    prefix: str,
    allowed_exts: set[str],
    max_mb: int,
    label: str,
    storage: MediaStorage,
    previous_name: str | None = None,
) -> str:
    """Validate upload extension and size, save via storage, and delete replaced asset."""
    filename = upload.filename or ""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in allowed_exts:
        allowed_str = ", ".join(sorted(allowed_exts))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={field_name: [f"{label} must be one of: {allowed_str}."]},
        )

    max_bytes = max_mb * 1024 * 1024
    content = await upload.read()
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={field_name: [f"{label} size must not exceed {max_mb} MB."]},
        )

    target_name = build_storage_name(prefix, filename)
    stored_name = storage.save(target_name, content, upload.content_type or "")
    if previous_name and previous_name != stored_name:
        storage.delete(previous_name)
    return stored_name
