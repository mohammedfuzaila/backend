"""Singleton section endpoints: /api/hero/, /api/about/, /api/seo/, /api/settings/."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.cache import clear_portfolio_cache
from app.core.dependencies import require_authenticated_admin
from app.db.session import get_db
from app.models import AboutSection, AdminUser, HeroSection, SeoSettings, SiteSettings
from app.schemas.portfolio import (
    serialize_about,
    serialize_hero,
    serialize_seo,
    serialize_site_settings,
)
from app.services.uploads import (
    IMAGE_EXTS,
    PDF_EXTS,
    VIDEO_EXTS,
    parse_flexible_payload,
    validate_and_save_upload,
)
from app.storage.postgres import PostgresMediaStorage

router = APIRouter(prefix="/api", tags=["sections"])


def _base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


async def _patch_singleton(
    *,
    request: Request,
    db: Session,
    model_cls: type[Any],
    allowed_fields: set[str],
    file_specs: dict[str, tuple[str, set[str], int, str]],
    serializer: Callable[..., dict[str, Any]],
    pass_base_url: bool = True,
):
    try:
        instance = db.scalar(select(model_cls).order_by(model_cls.id.asc()).limit(1))
        if not instance:
            instance = model_cls()
            db.add(instance)
            db.flush()

        data, uploads = await parse_flexible_payload(request, file_fields=set(file_specs.keys()))
        storage = PostgresMediaStorage(db)

        for field, value in data.items():
            if field in file_specs and value is None:
                old_name = getattr(instance, field, None)
                if old_name:
                    storage.delete(old_name)
                setattr(instance, field, None)
            elif field in allowed_fields:
                setattr(instance, field, value)

        for field, upload in uploads.items():
            prefix, exts, max_mb, label = file_specs[field]
            old_name = getattr(instance, field, None)
            stored_name = await validate_and_save_upload(
                field_name=field,
                upload=upload,
                prefix=prefix,
                allowed_exts=exts,
                max_mb=max_mb,
                label=label,
                storage=storage,
                previous_name=old_name,
            )
            setattr(instance, field, stored_name)

        db.commit()
        db.refresh(instance)
        clear_portfolio_cache()
        if pass_base_url:
            return serializer(instance, _base_url(request))
        return serializer(instance)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"error": str(exc)},
        )


def _get_singleton(
    *,
    request: Request,
    db: Session,
    model_cls: type[Any],
    serializer: Callable[..., dict[str, Any]],
    active_only: bool = False,
    pass_base_url: bool = True,
):
    try:
        stmt = select(model_cls).order_by(model_cls.id.asc()).limit(1)
        if active_only:
            stmt = select(model_cls).where(model_cls.is_active.is_(True)).order_by(model_cls.id.asc()).limit(1)
        instance = db.scalar(stmt)
        if not instance:
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        if pass_base_url:
            return serializer(instance, _base_url(request))
        return serializer(instance)
    except SQLAlchemyError:
        return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/hero/")
def get_hero(request: Request, db: Session = Depends(get_db)):
    return _get_singleton(
        request=request,
        db=db,
        model_cls=HeroSection,
        serializer=serialize_hero,
        active_only=True,
    )


@router.patch("/hero/")
async def patch_hero(
    request: Request,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    return await _patch_singleton(
        request=request,
        db=db,
        model_cls=HeroSection,
        allowed_fields={
            "name",
            "tagline",
            "subtitle",
            "badge_text",
            "location",
            "impact_metrics",
            "cta_primary_text",
            "cta_secondary_text",
            "show_open_to_work",
            "is_active",
        },
        file_specs={
            "profile_image": ("hero", IMAGE_EXTS, 5, "Profile image"),
            "resume_file": ("resume", PDF_EXTS, 10, "Resume PDF"),
            "video_file": ("hero", VIDEO_EXTS, 50, "Hero video"),
        },
        serializer=serialize_hero,
    )


@router.get("/about/")
def get_about(request: Request, db: Session = Depends(get_db)):
    return _get_singleton(
        request=request,
        db=db,
        model_cls=AboutSection,
        serializer=serialize_about,
        active_only=True,
    )


@router.patch("/about/")
async def patch_about(
    request: Request,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    return await _patch_singleton(
        request=request,
        db=db,
        model_cls=AboutSection,
        allowed_fields={
            "bio_1",
            "bio_2",
            "bio_3",
            "headline_role",
            "location",
            "highlight_tags",
            "skills_tagline",
            "differentiators",
            "stats",
            "achievements",
            "languages",
            "projects_count",
            "clients_count",
            "years_experience",
            "satisfaction_rate",
            "show_open_to_work",
            "is_active",
        },
        file_specs={"profile_image": ("about", IMAGE_EXTS, 5, "Profile image")},
        serializer=serialize_about,
    )


@router.get("/seo/")
def get_seo(request: Request, db: Session = Depends(get_db)):
    return _get_singleton(
        request=request,
        db=db,
        model_cls=SeoSettings,
        serializer=serialize_seo,
        active_only=False,
    )


@router.patch("/seo/")
async def patch_seo(
    request: Request,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    return await _patch_singleton(
        request=request,
        db=db,
        model_cls=SeoSettings,
        allowed_fields={"meta_title", "meta_description", "keywords"},
        file_specs={"og_image": ("seo", IMAGE_EXTS, 5, "OG image")},
        serializer=serialize_seo,
    )


@router.get("/settings/")
def get_site_settings(request: Request, db: Session = Depends(get_db)):
    return _get_singleton(
        request=request,
        db=db,
        model_cls=SiteSettings,
        serializer=serialize_site_settings,
        active_only=False,
        pass_base_url=False,
    )


@router.patch("/settings/")
async def patch_site_settings(
    request: Request,
    _admin: AdminUser = Depends(require_authenticated_admin),
    db: Session = Depends(get_db),
):
    return await _patch_singleton(
        request=request,
        db=db,
        model_cls=SiteSettings,
        allowed_fields={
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
            "contact_email",
            "contact_phone",
            "contact_location",
            "availability_text",
            "footer_bio",
            "footer_tech_stack",
        },
        file_specs={},
        serializer=serialize_site_settings,
        pass_base_url=False,
    )
