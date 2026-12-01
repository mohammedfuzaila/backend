"""Tests for PostgreSQL media storage, upload validation, Range (206/416), ETag (304), and cleanup."""

import hashlib
import io

from fastapi.testclient import TestClient

from app.models import MediaFile


def test_upload_extension_and_size_validation(
    client: TestClient, admin_headers: dict[str, str]
):
    bad_ext = client.patch(
        "/api/hero/",
        files={"profile_image": ("malware.exe", io.BytesIO(b"MZ123"), "application/octet-stream")},
        headers=admin_headers,
    )
    assert bad_ext.status_code == 400

    oversize_img = client.patch(
        "/api/hero/",
        files={"profile_image": ("huge.png", io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)), "image/png")},
        headers=admin_headers,
    )
    assert oversize_img.status_code == 400

    bad_pdf_ext = client.patch(
        "/api/hero/",
        files={"resume_file": ("resume.docx", io.BytesIO(b"doc"), "application/msword")},
        headers=admin_headers,
    )
    assert bad_pdf_ext.status_code == 400

    oversize_pdf = client.patch(
        "/api/hero/",
        files={
            "resume_file": (
                "big.pdf",
                io.BytesIO(b"%PDF-" + b"a" * (10 * 1024 * 1024)),
                "application/pdf",
            )
        },
        headers=admin_headers,
    )
    assert oversize_pdf.status_code == 400


def test_media_etag_304_range_206_416_and_cascade_cleanup(
    client: TestClient, db_session, admin_headers: dict[str, str]
):
    payload_bytes = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    proj_resp = client.post(
        "/api/projects/",
        data={"title": "MediaProj", "description": "With image", "category": "saas"},
        files={"image": ("preview.png", io.BytesIO(payload_bytes), "image/png")},
        headers=admin_headers,
    )
    assert proj_resp.status_code == 201
    proj_data = proj_resp.json()
    media_path = proj_data["image_url"].split("testserver", 1)[1]
    assert db_session.query(MediaFile).count() == 1

    # Full 200 response
    full = client.get(media_path)
    assert full.status_code == 200
    assert full.content == payload_bytes
    expected_etag = f'"{hashlib.md5(payload_bytes).hexdigest()}"'
    assert full.headers["etag"] == expected_etag
    assert full.headers["cache-control"] == "public, max-age=86400"
    assert full.headers["accept-ranges"] == "bytes"

    # ETag 304 Not Modified
    not_mod = client.get(media_path, headers={"If-None-Match": expected_etag})
    assert not_mod.status_code == 304
    assert not_mod.headers["etag"] == expected_etag

    # Partial 206 Range: explicit bounds
    partial = client.get(media_path, headers={"Range": "bytes=0-9"})
    assert partial.status_code == 206
    assert partial.content == b"0123456789"
    assert partial.headers["content-range"] == f"bytes 0-9/{len(payload_bytes)}"

    # Partial 206 Range: suffix
    suffix = client.get(media_path, headers={"Range": "bytes=-4"})
    assert suffix.status_code == 206
    assert suffix.content == b"WXYZ"

    # Invalid Range -> 416
    oob = client.get(media_path, headers={"Range": "bytes=9999-"})
    assert oob.status_code == 416
    assert oob.headers["content-range"] == f"bytes */{len(payload_bytes)}"

    # Deleting project cleans up stored MediaFile row
    del_resp = client.delete(f"/api/projects/{proj_data['id']}/", headers=admin_headers)
    assert del_resp.status_code == 204
    db_session.expire_all()
    assert db_session.query(MediaFile).count() == 0
    assert client.get(media_path).status_code == 404
