"""Analytics tracking endpoints (/api/visit/, /api/track/) and admin dashboard stats."""

import calendar
import re
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.dependencies import require_authenticated_admin
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import (
    AdminUser,
    AnalyticsEvent,
    BlogPost,
    Certificate,
    ContactMessage,
    MediaFile,
    Project,
    SiteVisit,
    Skill,
    Testimonial,
)
from app.schemas.analytics import TrackEventRequest, VisitCreateRequest

router = APIRouter(prefix="/api", tags=["analytics"])

PROJECT_CLICK_EVENTS = (
    "project_open",
    "project_live_click",
    "project_play_click",
    "project_github_click",
)


def _detect_device(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    return "mobile" if re.search(r"Mobile|Android|iPhone|iPad", ua, re.IGNORECASE) else "desktop"


visit_shared_limit = limiter.shared_limit("30/hour", scope="visit")


@router.post("/visit/")
@visit_shared_limit
def track_visit(
    request: Request,
    payload: VisitCreateRequest | None = None,
    db: Session = Depends(get_db),
):
    req_data = payload or VisitCreateRequest()
    try:
        path = str(req_data.path or "/")[:255]
        raw_ref = str(req_data.referrer or "")
        ref_host = urlparse(raw_ref).netloc[:255] if raw_ref else ""
        visit = SiteVisit(
            path=path,
            device_type=_detect_device(request),
            referrer=ref_host,
        )
        db.add(visit)
        db.commit()
        return {"status": "recorded"}
    except SQLAlchemyError:
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "ignored"},
        )


@router.post("/track/")
@visit_shared_limit
def track_event(
    request: Request,
    payload: TrackEventRequest,
    db: Session = Depends(get_db),
):
    event_type = str(payload.event_type or "").strip()[:64]
    if not event_type:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "event_type required"},
        )
    label = str(payload.label or "").strip()[:255]
    target_id: int | None = None
    if payload.target_id is not None:
        try:
            target_id = int(payload.target_id)
        except (TypeError, ValueError):
            target_id = None

    try:
        event = AnalyticsEvent(
            event_type=event_type,
            label=label,
            target_id=target_id,
            device_type=_detect_device(request),
        )
        db.add(event)
        db.commit()
        return {"status": "recorded"}
    except SQLAlchemyError:
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "ignored"},
        )


@router.get("/admin/stats/")
def dashboard_stats(
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    try:
        now = datetime.now(timezone.utc)

        # Compute monthly visit counts in Python for identical behavior on PostgreSQL and SQLite.
        month_counter: Counter[tuple[int, int]] = Counter()
        device_counter: Counter[str] = Counter()
        for ts, dev in db.execute(select(SiteVisit.timestamp, SiteVisit.device_type)).all():
            if ts is not None:
                aware_ts = ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts
                month_counter[(aware_ts.year, aware_ts.month)] += 1
            device_counter[dev or "desktop"] += 1

        chart_data = []
        for i in range(5, -1, -1):
            total_months = now.year * 12 + (now.month - 1) - i
            yr = total_months // 12
            m = total_months % 12 + 1
            month_abbr = calendar.month_abbr[m]
            chart_data.append(
                {
                    "month": f"{month_abbr} {str(yr)[2:]}",
                    "views": month_counter.get((yr, m), 0),
                }
            )

        top_rows = db.execute(
            select(AnalyticsEvent.label, func.count(AnalyticsEvent.id).label("clicks"))
            .where(AnalyticsEvent.event_type.in_(PROJECT_CLICK_EVENTS))
            .where(AnalyticsEvent.label != "")
            .group_by(AnalyticsEvent.label)
            .order_by(func.count(AnalyticsEvent.id).desc())
            .limit(5)
        ).all()
        top_projects = [{"label": row.label, "clicks": row.clicks} for row in top_rows]

        media_bytes = (
            db.scalar(select(func.coalesce(func.sum(func.length(MediaFile.content)), 0))) or 0
        )

        return {
            "total_projects": db.scalar(select(func.count(Project.id))) or 0,
            "total_skills": db.scalar(select(func.count(Skill.id))) or 0,
            "total_messages": db.scalar(select(func.count(ContactMessage.id))) or 0,
            "unread_messages": db.scalar(
                select(func.count(ContactMessage.id)).where(ContactMessage.is_read.is_(False))
            )
            or 0,
            "total_blogs": db.scalar(select(func.count(BlogPost.id))) or 0,
            "published_blogs": db.scalar(
                select(func.count(BlogPost.id)).where(BlogPost.is_published.is_(True))
            )
            or 0,
            "total_testimonials": db.scalar(select(func.count(Testimonial.id))) or 0,
            "total_certificates": db.scalar(select(func.count(Certificate.id))) or 0,
            "total_visits": db.scalar(select(func.count(SiteVisit.id))) or 0,
            "resume_downloads": db.scalar(
                select(func.count(AnalyticsEvent.id)).where(
                    AnalyticsEvent.event_type == "resume_download"
                )
            )
            or 0,
            "project_clicks": db.scalar(
                select(func.count(AnalyticsEvent.id)).where(
                    AnalyticsEvent.event_type.in_(PROJECT_CLICK_EVENTS)
                )
            )
            or 0,
            "media_files_count": db.scalar(select(func.count(MediaFile.id))) or 0,
            "media_storage_mb": round(media_bytes / (1024 * 1024), 2),
            "top_projects": top_projects,
            "device_breakdown": {
                "desktop": device_counter.get("desktop", 0),
                "mobile": device_counter.get("mobile", 0),
            },
            "chartData": chart_data,
        }
    except SQLAlchemyError:
        return {
            "total_projects": 0,
            "total_skills": 0,
            "total_messages": 0,
            "unread_messages": 0,
            "total_blogs": 0,
            "published_blogs": 0,
            "total_testimonials": 0,
            "total_certificates": 0,
            "total_visits": 0,
            "resume_downloads": 0,
            "project_clicks": 0,
            "top_projects": [],
            "device_breakdown": {"desktop": 0, "mobile": 0},
            "chartData": [],
        }
