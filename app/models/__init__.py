"""SQLAlchemy 2.0 ORM models ported from Django api/models.py plus auth & token tables."""

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class AdminUser(Base):
    """Single-role admin/staff user stored with Argon2 password hash."""

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_staff: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class RefreshToken(Base):
    """Issued JWT refresh tokens with rotation & blacklist tracking."""

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("admin_users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_blacklisted: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class HeroSection(Base):
    __tablename__ = "hero_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), default="Anaikar Mohammed Fuzail", nullable=False)
    tagline: Mapped[str] = mapped_column(
        String(500),
        default="Software Engineer & Python Full Stack Developer & AI QA Automation Lead",
        nullable=False,
    )
    subtitle: Mapped[str] = mapped_column(
        Text, default="Crafting web experiences with precision and creativity.", nullable=False
    )
    badge_text: Mapped[str] = mapped_column(
        String(200), default="Software Engineer · Open to Full-Time Roles", nullable=False
    )
    location: Mapped[str] = mapped_column(String(200), default="Bengaluru, India", nullable=False)
    impact_metrics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    resume_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    profile_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    external_resume_url: Mapped[str] = mapped_column(
        String(500), default="", server_default="", nullable=False
    )
    external_video_url: Mapped[str] = mapped_column(
        String(500), default="", server_default="", nullable=False
    )
    external_image_url: Mapped[str] = mapped_column(
        String(500), default="", server_default="", nullable=False
    )
    cta_primary_text: Mapped[str] = mapped_column(String(100), default="Explore Projects", nullable=False)
    cta_secondary_text: Mapped[str] = mapped_column(String(100), default="Download Resume", nullable=False)
    show_open_to_work: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AboutSection(Base):
    __tablename__ = "about_sections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bio_1: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bio_2: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bio_3: Mapped[str] = mapped_column(Text, default="", nullable=False)
    profile_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    headline_role: Mapped[str] = mapped_column(
        String(200), default="Software Engineer | Python Full Stack Developer", nullable=False
    )
    location: Mapped[str] = mapped_column(String(200), default="Bengaluru, India", nullable=False)
    highlight_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    skills_tagline: Mapped[str] = mapped_column(
        String(300),
        default="Python · Django · FastAPI · React · Playwright MCP",
        nullable=False,
    )
    differentiators: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    stats: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    languages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    projects_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    clients_count: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    satisfaction_rate: Mapped[int] = mapped_column(Integer, default=35, nullable=False)
    show_open_to_work: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    icon: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    level: Mapped[int] = mapped_column(Integer, default=80, nullable=False)
    color: Mapped[str] = mapped_column(String(20), default="#6C63FF", nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    role_label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    long_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    highlights: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    live_url: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    play_store_url: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    github_url: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    tech_tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="web", nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(String(20), default="work", nullable=False)
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    duration: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    achievements: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Certificate(Base):
    __tablename__ = "certificates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    issuer: Mapped[str] = mapped_column(String(200), nullable=False)
    date: Mapped[str] = mapped_column(String(100), nullable=False)
    image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verify_url: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Testimonial(Base):
    __tablename__ = "testimonials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    avatar: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rating: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class BlogPost(Base):
    __tablename__ = "blog_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    cover_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="General", nullable=False)
    read_time: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class ContactMessage(Base):
    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SocialLink(Base):
    __tablename__ = "social_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(String(200), nullable=False)
    icon: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SeoSettings(Base):
    __tablename__ = "seo_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    meta_title: Mapped[str] = mapped_column(
        String(300), default="AMF Portfolio | Full Stack Developer", nullable=False
    )
    meta_description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    og_image: Mapped[str | None] = mapped_column(String(255), nullable=True)
    keywords: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SiteSettings(Base):
    __tablename__ = "site_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    show_hero: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_about: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_skills: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_projects: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_experience: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_education: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_services: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_certificates: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_testimonials: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_blog: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_contact: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    maintenance_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    contact_email: Mapped[str] = mapped_column(
        String(254), default="anaikarmohammedfuzail57@gmail.com", nullable=False
    )
    contact_phone: Mapped[str] = mapped_column(String(50), default="+91 8870539407", nullable=False)
    contact_location: Mapped[str] = mapped_column(String(200), default="Bengaluru, India", nullable=False)
    availability_text: Mapped[str] = mapped_column(
        String(200), default="For freelance & full-time roles", nullable=False
    )
    footer_bio: Mapped[str] = mapped_column(
        Text,
        default="Software Engineer & Python Full Stack Developer building scalable web, mobile, and AI-automated systems.",
        nullable=False,
    )
    footer_tech_stack: Mapped[str] = mapped_column(
        String(200),
        default="React · FastAPI · Tailwind CSS",
        server_default="React · FastAPI · Tailwind CSS",
        nullable=False,
    )
    section_content: Mapped[dict] = mapped_column(
        JSON,
        default=dict,
        server_default=text("'{}'"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    icon: Mapped[str] = mapped_column(String(100), default="code", nullable=False)
    features: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class MediaFile(Base):
    __tablename__ = "media_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SiteVisit(Base):
    __tablename__ = "site_visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    path: Mapped[str] = mapped_column(String(255), default="/", nullable=False)
    device_type: Mapped[str] = mapped_column(String(32), default="desktop", nullable=False)
    referrer: Mapped[str] = mapped_column(String(255), default="", nullable=False)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    target_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    device_type: Mapped[str] = mapped_column(String(32), default="desktop", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
