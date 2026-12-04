"""Pydantic v2 serialization helpers and schemas matching Django DRF output."""

from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field


def format_media_url(path_value: str | None, base_url: str = "") -> str | None:
    """Convert stored media path into full API media URL matching DRF FileField/ImageField."""
    if not path_value:
        return None
    if path_value.startswith(("http://", "https://")):
        return path_value
    rel = path_value if path_value.startswith("/api/media/") else f"/api/media/{quote(path_value.lstrip('/'))}"
    if base_url:
        return f"{base_url.rstrip('/')}{rel}"
    return rel


def iso_dt(dt: datetime | None) -> str | None:
    """Serialize datetime consistently as ISO-8601 string."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class SkillSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    icon: str
    level: int
    color: str
    order: int
    is_active: bool


class ExperienceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    role: str
    company: str
    duration: str
    location: str
    description: str
    achievements: list[Any]
    order: int
    is_active: bool


class SocialLinkSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    platform: str
    url: str
    icon: str
    order: int
    is_active: bool


class ServiceSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str
    icon: str
    features: list[Any]
    order: int
    is_active: bool


class SiteSettingsSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    show_hero: bool
    show_about: bool
    show_skills: bool
    show_projects: bool
    show_experience: bool
    show_education: bool
    show_services: bool
    show_certificates: bool
    show_testimonials: bool
    show_blog: bool
    show_contact: bool
    maintenance_mode: bool
    contact_email: str
    contact_phone: str
    contact_location: str
    availability_text: str
    footer_bio: str
    footer_tech_stack: str
    section_content: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime


def serialize_hero(obj: Any, base_url: str = "") -> dict[str, Any]:
    ext_image = (getattr(obj, "external_image_url", "") or "").strip()
    ext_resume = (getattr(obj, "external_resume_url", "") or "").strip()
    ext_video = (getattr(obj, "external_video_url", "") or "").strip()

    profile_url = ext_image or format_media_url(obj.profile_image, base_url)
    resume_url = ext_resume or format_media_url(obj.resume_file, base_url)
    video_url = ext_video or format_media_url(obj.video_file, base_url)
    return {
        "id": obj.id,
        "profile_image_url": profile_url,
        "resume_file_url": resume_url,
        "video_file_url": video_url,
        "external_image_url": ext_image,
        "external_resume_url": ext_resume,
        "external_video_url": ext_video,
        "uploaded_profile_image_url": format_media_url(obj.profile_image, base_url),
        "uploaded_resume_file_url": format_media_url(obj.resume_file, base_url),
        "uploaded_video_file_url": format_media_url(obj.video_file, base_url),
        "name": obj.name,
        "tagline": obj.tagline,
        "subtitle": obj.subtitle,
        "badge_text": obj.badge_text,
        "location": obj.location,
        "impact_metrics": obj.impact_metrics or [],
        "resume_file": resume_url,
        "profile_image": profile_url,
        "video_file": video_url,
        "cta_primary_text": obj.cta_primary_text,
        "cta_secondary_text": obj.cta_secondary_text,
        "show_open_to_work": obj.show_open_to_work,
        "is_active": obj.is_active,
        "updated_at": iso_dt(obj.updated_at),
    }


def serialize_about(obj: Any, base_url: str = "") -> dict[str, Any]:
    profile_url = format_media_url(obj.profile_image, base_url)
    return {
        "id": obj.id,
        "profile_image_url": profile_url,
        "bio_1": obj.bio_1,
        "bio_2": obj.bio_2,
        "bio_3": obj.bio_3,
        "profile_image": profile_url,
        "headline_role": obj.headline_role,
        "location": obj.location,
        "highlight_tags": obj.highlight_tags or [],
        "skills_tagline": obj.skills_tagline,
        "differentiators": obj.differentiators or [],
        "stats": obj.stats or [],
        "achievements": obj.achievements or [],
        "languages": obj.languages or [],
        "projects_count": obj.projects_count,
        "clients_count": obj.clients_count,
        "years_experience": obj.years_experience,
        "satisfaction_rate": obj.satisfaction_rate,
        "show_open_to_work": obj.show_open_to_work,
        "is_active": obj.is_active,
        "updated_at": iso_dt(obj.updated_at),
    }


def serialize_seo(obj: Any, base_url: str = "") -> dict[str, Any]:
    og_url = format_media_url(obj.og_image, base_url)
    return {
        "id": obj.id,
        "og_image_url": og_url,
        "meta_title": obj.meta_title,
        "meta_description": obj.meta_description,
        "og_image": og_url,
        "keywords": obj.keywords,
        "updated_at": iso_dt(obj.updated_at),
    }


def serialize_site_settings(obj: Any) -> dict[str, Any]:
    data = SiteSettingsSchema.model_validate(obj).model_dump(mode="json")
    data["section_content"] = data.get("section_content") or {}
    data["updated_at"] = iso_dt(obj.updated_at)
    return data


def serialize_skill(obj: Any) -> dict[str, Any]:
    return SkillSchema.model_validate(obj).model_dump(mode="json")


def serialize_project(obj: Any, base_url: str = "") -> dict[str, Any]:
    image_url = format_media_url(obj.image, base_url)
    return {
        "id": obj.id,
        "image_url": image_url,
        "title": obj.title,
        "role_label": obj.role_label,
        "description": obj.description,
        "long_description": obj.long_description,
        "highlights": obj.highlights or [],
        "image": image_url,
        "live_url": obj.live_url,
        "play_store_url": obj.play_store_url,
        "github_url": obj.github_url,
        "tech_tags": obj.tech_tags or [],
        "category": obj.category,
        "is_featured": obj.is_featured,
        "order": obj.order,
        "is_active": obj.is_active,
        "created_at": iso_dt(obj.created_at),
    }


def serialize_experience(obj: Any) -> dict[str, Any]:
    return ExperienceSchema.model_validate(obj).model_dump(mode="json")


def serialize_certificate(obj: Any, base_url: str = "") -> dict[str, Any]:
    image_url = format_media_url(obj.image, base_url)
    return {
        "id": obj.id,
        "image_url": image_url,
        "title": obj.title,
        "issuer": obj.issuer,
        "date": obj.date,
        "image": image_url,
        "verify_url": obj.verify_url,
        "order": obj.order,
        "is_active": obj.is_active,
    }


def serialize_testimonial(obj: Any, base_url: str = "") -> dict[str, Any]:
    avatar_url = format_media_url(obj.avatar, base_url)
    return {
        "id": obj.id,
        "avatar_url": avatar_url,
        "name": obj.name,
        "role": obj.role,
        "company": obj.company,
        "message": obj.message,
        "avatar": avatar_url,
        "rating": obj.rating,
        "order": obj.order,
        "is_active": obj.is_active,
    }


def serialize_blog(obj: Any, base_url: str = "") -> dict[str, Any]:
    cover_url = format_media_url(obj.cover_image, base_url)
    return {
        "id": obj.id,
        "cover_image_url": cover_url,
        "title": obj.title,
        "slug": obj.slug,
        "excerpt": obj.excerpt,
        "content": obj.content,
        "cover_image": cover_url,
        "tags": obj.tags or [],
        "category": obj.category,
        "read_time": obj.read_time,
        "is_published": obj.is_published,
        "created_at": iso_dt(obj.created_at),
        "updated_at": iso_dt(obj.updated_at),
    }


def serialize_social_link(obj: Any) -> dict[str, Any]:
    return SocialLinkSchema.model_validate(obj).model_dump(mode="json")


def serialize_service(obj: Any) -> dict[str, Any]:
    return ServiceSchema.model_validate(obj).model_dump(mode="json")
