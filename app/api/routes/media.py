"""PostgreSQL media streaming endpoint supporting ETag (304), Range (206/416), and Cache-Control."""

import hashlib
import re
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.storage.postgres import PostgresMediaStorage

router = APIRouter(tags=["media"])

CACHE_CONTROL_HEADER = "public, max-age=86400"


@router.get("/api/media/{name:path}")
def serve_media(name: str, request: Request, db: Session = Depends(get_db)) -> Response:
    decoded_name = unquote(name).lstrip("/")
    storage = PostgresMediaStorage(db)
    stored = storage.get(decoded_name)
    if not stored:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")

    data = stored.content
    total_len = len(data)
    etag = f'"{hashlib.md5(data).hexdigest()}"'

    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=status.HTTP_304_NOT_MODIFIED,
            headers={
                "ETag": etag,
                "Cache-Control": CACHE_CONTROL_HEADER,
                "Accept-Ranges": "bytes",
            },
        )

    range_header = request.headers.get("range", "").strip()
    if range_header.startswith("bytes="):
        match = re.match(r"^bytes=(\d*)-(\d*)$", range_header)
        if match and (match.group(1) or match.group(2)):
            start_str, end_str = match.group(1), match.group(2)
            if start_str == "":
                suffix_len = int(end_str)
                start = max(0, total_len - suffix_len)
                end = total_len - 1
            else:
                start = int(start_str)
                end = int(end_str) if end_str else total_len - 1

            if total_len == 0 or start >= total_len or end < start:
                return Response(
                    status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                    headers={"Content-Range": f"bytes */{total_len}"},
                )

            end = min(end, total_len - 1)
            chunk = data[start : end + 1]
            return Response(
                content=chunk,
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type=stored.content_type,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{total_len}",
                    "Content-Length": str(len(chunk)),
                    "Accept-Ranges": "bytes",
                    "ETag": etag,
                    "Cache-Control": CACHE_CONTROL_HEADER,
                },
            )

    return Response(
        content=data,
        status_code=status.HTTP_200_OK,
        media_type=stored.content_type,
        headers={
            "Content-Length": str(total_len),
            "Accept-Ranges": "bytes",
            "ETag": etag,
            "Cache-Control": CACHE_CONTROL_HEADER,
        },
    )
