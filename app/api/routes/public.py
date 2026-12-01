"""Public read endpoints: root redirect, API index, health check, bootstrap portfolio cache, sitemap, robots."""

import logging
import os
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cache import get_portfolio_cache, set_portfolio_cache
from app.core.config import get_settings
from app.core.dependencies import get_current_user_optional
from app.db.session import get_db
from app.models import (
    AboutSection,
    AdminUser,
    BlogPost,
    Certificate,
    Experience,
    HeroSection,
    Project,
    SeoSettings,
    Service,
    SiteSettings,
    Skill,
    SocialLink,
    Testimonial,
)
from app.schemas.portfolio import (
    serialize_about,
    serialize_blog,
    serialize_certificate,
    serialize_experience,
    serialize_hero,
    serialize_project,
    serialize_seo,
    serialize_service,
    serialize_site_settings,
    serialize_skill,
    serialize_social_link,
    serialize_testimonial,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["public"])


def _request_base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/", include_in_schema=False)
def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/api/", status_code=status.HTTP_302_FOUND)


@router.get("/api/")
def api_root(request: Request) -> dict[str, str]:
    base = _request_base_url(request)
    return {
        "skills": f"{base}/api/skills/",
        "projects": f"{base}/api/projects/",
        "experience": f"{base}/api/experience/",
        "certificates": f"{base}/api/certificates/",
        "testimonials": f"{base}/api/testimonials/",
        "blogs": f"{base}/api/blogs/",
        "contact": f"{base}/api/contact/",
        "social-links": f"{base}/api/social-links/",
        "services": f"{base}/api/services/",
    }


@router.get("/api/health/")
def health_check(
    db: Session = Depends(get_db),
    current_user: AdminUser | None = Depends(get_current_user_optional),
):
    is_admin = bool(current_user and current_user.is_active and current_user.is_staff)
    result: dict = {"status": "ok", "database": "unknown"}
    try:
        db.execute(text("SELECT 1"))
        result["database"] = "connected"
        if is_admin:
            tables = inspect(db.get_bind()).get_table_names()
            result["tables_found"] = len(tables)
            result["has_hero_table"] = "hero_sections" in tables
            result["db_engine"] = db.get_bind().dialect.name
            result["database_url_set"] = bool(os.getenv("DATABASE_URL"))
            result["migration_needed"] = not result["has_hero_table"]
        return JSONResponse(status_code=status.HTTP_200_OK, content=result)
    except SQLAlchemyError as exc:
        logger.error("Health check DB failure: %s", exc)
        result["status"] = "error"
        result["database"] = "failed"
        if is_admin:
            result["error"] = str(exc)
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=result)


@router.get("/api/portfolio/")
def portfolio_bootstrap(request: Request, db: Session = Depends(get_db)):
    base_url = _request_base_url(request)
    cache_key = f"portfolio_bootstrap_v1:{base_url}"
    cached = get_portfolio_cache(cache_key)
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_200_OK, content=cached)

    try:
        settings_obj = db.scalar(select(SiteSettings).order_by(SiteSettings.id.asc()).limit(1))
        hero_obj = db.scalar(
            select(HeroSection)
            .where(HeroSection.is_active.is_(True))
            .order_by(HeroSection.id.asc())
            .limit(1)
        )
        about_obj = db.scalar(
            select(AboutSection)
            .where(AboutSection.is_active.is_(True))
            .order_by(AboutSection.id.asc())
            .limit(1)
        )
        seo_obj = db.scalar(select(SeoSettings).order_by(SeoSettings.id.asc()).limit(1))

        skills = db.scalars(
            select(Skill)
            .where(Skill.is_active.is_(True))
            .order_by(Skill.order.asc(), Skill.name.asc())
        ).all()
        services = db.scalars(
            select(Service)
            .where(Service.is_active.is_(True))
            .order_by(Service.order.asc())
        ).all()
        projects = db.scalars(
            select(Project)
            .where(Project.is_active.is_(True))
            .order_by(Project.is_featured.desc(), Project.order.asc(), Project.created_at.desc())
        ).all()
        experiences = db.scalars(
            select(Experience)
            .where(Experience.is_active.is_(True))
            .order_by(Experience.order.asc())
        ).all()
        certificates = db.scalars(
            select(Certificate)
            .where(Certificate.is_active.is_(True))
            .order_by(Certificate.order.asc(), Certificate.date.desc())
        ).all()
        testimonials = db.scalars(
            select(Testimonial)
            .where(Testimonial.is_active.is_(True))
            .order_by(Testimonial.order.asc())
        ).all()
        blogs = db.scalars(
            select(BlogPost)
            .where(BlogPost.is_published.is_(True))
            .order_by(BlogPost.created_at.desc())
            .limit(3)
        ).all()
        social_links = db.scalars(
            select(SocialLink)
            .where(SocialLink.is_active.is_(True))
            .order_by(SocialLink.order.asc())
        ).all()

        payload = {
            "settings": serialize_site_settings(settings_obj) if settings_obj else None,
            "hero": serialize_hero(hero_obj, base_url) if hero_obj else None,
            "about": serialize_about(about_obj, base_url) if about_obj else None,
            "seo": serialize_seo(seo_obj, base_url) if seo_obj else None,
            "skills": [serialize_skill(item) for item in skills],
            "services": [serialize_service(item) for item in services],
            "projects": [serialize_project(item, base_url) for item in projects],
            "experience": [serialize_experience(item) for item in experiences],
            "certificates": [serialize_certificate(item, base_url) for item in certificates],
            "testimonials": [serialize_testimonial(item, base_url) for item in testimonials],
            "blogs": [serialize_blog(item, base_url) for item in blogs],
            "social_links": [serialize_social_link(item) for item in social_links],
        }
        set_portfolio_cache(cache_key, payload)
        return JSONResponse(status_code=status.HTTP_200_OK, content=payload)
    except SQLAlchemyError as exc:
        logger.error("Portfolio bootstrap query failure: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": str(exc)},
        )


@router.get("/api/sitemap.xml")
def sitemap_xml(db: Session = Depends(get_db)) -> Response:
    base_url = get_settings().FRONTEND_URL.rstrip("/")
    urls = [
        f"{base_url}/",
        f"{base_url}/blog",
    ]
    try:
        slugs = db.scalars(
            select(BlogPost.slug)
            .where(BlogPost.is_published.is_(True))
            .order_by(BlogPost.created_at.desc())
        ).all()
        for slug in slugs:
            urls.append(f"{base_url}/blog/{escape(slug)}")
        proj_ids = db.scalars(
            select(Project.id)
            .where(Project.is_active.is_(True))
            .order_by(Project.is_featured.desc(), Project.order.asc(), Project.created_at.desc())
        ).all()
        for proj_id in proj_ids:
            urls.append(f"{base_url}/projects/{proj_id}")
    except SQLAlchemyError:
        pass

    items = "".join(f"<url><loc>{u}</loc><changefreq>weekly</changefreq></url>" for u in urls)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>'
    )
    return Response(content=xml, media_type="application/xml")


@router.get("/api/robots.txt")
def robots_txt() -> Response:
    base_url = get_settings().FRONTEND_URL.rstrip("/")
    body = f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {base_url}/api/sitemap.xml\n"
    return Response(content=body, media_type="text/plain")
