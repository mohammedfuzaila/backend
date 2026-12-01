"""Import a Django `dumpdata` JSON export into FastAPI SQLAlchemy PostgreSQL/SQLite tables."""

import argparse
import base64
import binascii
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cache import clear_portfolio_cache
from app.db.session import get_session_factory
from app.models import (
    AboutSection,
    AnalyticsEvent,
    BlogPost,
    Certificate,
    ContactMessage,
    Experience,
    HeroSection,
    MediaFile,
    Project,
    SeoSettings,
    Service,
    SiteSettings,
    SiteVisit,
    Skill,
    SocialLink,
    Testimonial,
)

# Ordered dependency list for insertion
IMPORT_ORDER: list[tuple[str, type[Any]]] = [
    ("api.sitesettings", SiteSettings),
    ("api.seosettings", SeoSettings),
    ("api.mediafile", MediaFile),
    ("api.herosection", HeroSection),
    ("api.aboutsection", AboutSection),
    ("api.skill", Skill),
    ("api.project", Project),
    ("api.experience", Experience),
    ("api.certificate", Certificate),
    ("api.testimonial", Testimonial),
    ("api.blogpost", BlogPost),
    ("api.sociallink", SocialLink),
    ("api.service", Service),
    ("api.contactmessage", ContactMessage),
    ("api.sitevisit", SiteVisit),
    ("api.analyticsevent", AnalyticsEvent),
]

MODEL_MAP: dict[str, type[Any]] = dict(IMPORT_ORDER)

SKIP_EXACT = {"auth.user", "auth.permission"}
SKIP_PREFIXES = ("auth.", "contenttypes.", "sessions.", "token_blacklist.", "admin.")

DATETIME_FIELDS = {"updated_at", "created_at", "timestamp"}
FILE_FIELDS = {
    "resume_file",
    "profile_image",
    "video_file",
    "image",
    "avatar",
    "cover_image",
    "og_image",
}


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _decode_binary(raw: Any) -> bytes:
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    if isinstance(raw, str):
        try:
            return base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Invalid base64 binary payload in MediaFile.content") from exc
    raise ValueError(f"Unsupported binary content type: {type(raw).__name__}")


def _map_fields(model_name: str, fields: dict[str, Any]) -> dict[str, Any]:
    mapped: dict[str, Any] = {}
    for key, value in fields.items():
        if key in DATETIME_FIELDS:
            mapped[key] = _parse_datetime(value)
        elif key in FILE_FIELDS:
            mapped[key] = value or None
        elif model_name == "api.mediafile" and key == "content":
            mapped[key] = _decode_binary(value)
        else:
            mapped[key] = value
    return mapped


def _sync_postgres_sequences(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        return
    for _, model_cls in IMPORT_ORDER:
        table_name = model_cls.__tablename__
        max_id = db.scalar(select(func.coalesce(func.max(model_cls.id), 1)))
        db.execute(
            text(
                "SELECT setval(pg_get_serial_sequence(:tbl, 'id'), :val, true)"
            ),
            {"tbl": table_name, "val": max_id},
        )


def import_dump(dump_path: Path, db: Session) -> dict[str, int]:
    """Load Django dumpdata JSON records into SQLAlchemy DB in dependency order."""
    if not dump_path.exists():
        raise FileNotFoundError(f"Dump file not found: {dump_path}")

    raw_records = json.loads(dump_path.read_text(encoding="utf-8"))
    if not isinstance(raw_records, list):
        raise ValueError("Expected top-level JSON array in Django dump file.")

    by_model: dict[str, list[dict[str, Any]]] = {model_name: [] for model_name, _ in IMPORT_ORDER}
    skipped_counts: Counter[str] = Counter()

    for record in raw_records:
        model_name = str(record.get("model", "")).lower()
        if model_name in SKIP_EXACT or model_name.startswith(SKIP_PREFIXES):
            skipped_counts[model_name] += 1
            continue
        if model_name not in MODEL_MAP:
            skipped_counts[model_name] += 1
            continue
        by_model[model_name].append(record)

    inserted_counts: dict[str, int] = {}
    for model_name, model_cls in IMPORT_ORDER:
        records = by_model.get(model_name, [])
        inserted = 0
        for rec in records:
            pk = rec.get("pk")
            attrs = _map_fields(model_name, rec.get("fields", {}))
            if pk is not None:
                attrs["id"] = pk
            db.add(model_cls(**attrs))
            inserted += 1
        db.flush()
        inserted_counts[model_cls.__tablename__] = inserted

    _sync_postgres_sequences(db)
    db.commit()
    clear_portfolio_cache()

    if skipped_counts:
        print("Skipped Django-internal models:", dict(skipped_counts))
    return inserted_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Django dumpdata JSON into FastAPI DB.")
    parser.add_argument("dump_file", help="Path to Django dumpdata JSON file (e.g. data_export.json)")
    args = parser.parse_args()

    try:
        session_factory = get_session_factory()
        with session_factory() as db:
            counts = import_dump(Path(args.dump_file), db)
        print("\nImported row counts per table:")
        for table, count in counts.items():
            print(f"  {table}: {count}")
    except (FileNotFoundError, ValueError, json.JSONDecodeError, SQLAlchemyError) as exc:
        print(f"Error importing dump: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
