"""Tests for CLI scripts: create_admin and import_django_dump."""

import base64
import json
from pathlib import Path

from app.core.security import verify_password
from app.models import (
    AboutSection,
    AdminUser,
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
from app.scripts.create_admin import create_admin_from_env
from app.scripts.import_django_dump import import_dump

DATA_EXPORT_PATH = Path(__file__).resolve().parents[2] / "legacy" / "data_export.json"


def test_create_admin_validation_and_duplicate_guard(app_instance, db_session, monkeypatch, capsys):
    # Missing env vars -> non-zero exit with clean message, no traceback
    monkeypatch.delenv("ADMIN_USERNAME", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert create_admin_from_env() == 1
    assert "ADMIN_USERNAME" in capsys.readouterr().err

    # Short password (<12 chars) -> rejected
    monkeypatch.setenv("ADMIN_USERNAME", "fuzail_admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "Short123!")
    assert create_admin_from_env() == 1
    err = capsys.readouterr().err
    assert "at least 12 characters" in err
    assert "Short123!" not in err

    # Weak common password (>=12 chars) -> rejected and never printed
    monkeypatch.setenv("ADMIN_PASSWORD", "password1234")
    assert create_admin_from_env() == 1
    err = capsys.readouterr().err
    assert "common" in err
    assert "password1234" not in err

    # Strong password -> succeeds & stores Argon2 hash
    strong_pw = "V3ry$trongPortfolioAdminKey!"
    monkeypatch.setenv("ADMIN_PASSWORD", strong_pw)
    assert create_admin_from_env() == 0
    out = capsys.readouterr().out
    assert strong_pw not in out

    # Duplicate username -> refuses overwrite cleanly
    assert create_admin_from_env() == 1
    assert "already exists" in capsys.readouterr().err

    user = db_session.query(AdminUser).filter_by(username="fuzail_admin").one()
    assert user.password_hash.startswith("$argon2")
    assert verify_password(strong_pw, user.password_hash)


def test_import_django_dump_skips_internals_and_decodes_media(app_instance, db_session, tmp_path):
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
    dump_payload = [
        {"model": "auth.user", "pk": 1, "fields": {"username": "legacy_admin"}},
        {"model": "auth.permission", "pk": 1, "fields": {"codename": "add_user"}},
        {"model": "contenttypes.contenttype", "pk": 1, "fields": {"app_label": "api"}},
        {"model": "sessions.session", "pk": "abc", "fields": {"session_data": "..."}},
        {"model": "token_blacklist.outstandingtoken", "pk": 1, "fields": {"jti": "xyz"}},
        {
            "model": "api.sitesettings",
            "pk": 1,
            "fields": {
                "show_hero": True,
                "maintenance_mode": False,
                "updated_at": "2026-12-01T10:00:00Z",
            },
        },
        {
            "model": "api.mediafile",
            "pk": 7,
            "fields": {
                "name": "resume/test.pdf",
                "content": base64.b64encode(pdf_bytes).decode("ascii"),
                "content_type": "application/pdf",
                "created_at": "2026-12-01T10:00:00Z",
            },
        },
        {
            "model": "api.herosection",
            "pk": 1,
            "fields": {
                "name": "Fuzail",
                "resume_file": "resume/test.pdf",
                "profile_image": "",
                "impact_metrics": [{"value": "3", "label": "Internships"}],
                "updated_at": "2026-12-01T10:00:00Z",
            },
        },
        {
            "model": "api.skill",
            "pk": 10,
            "fields": {"name": "Python", "category": "languages", "level": 92, "order": 1},
        },
    ]
    dump_file = tmp_path / "sample_dump.json"
    dump_file.write_text(json.dumps(dump_payload), encoding="utf-8")

    counts = import_dump(dump_file, db_session)
    assert counts["site_settings"] == 1
    assert counts["media_files"] == 1
    assert counts["hero_sections"] == 1
    assert counts["skills"] == 1
    # Skipped auth.user -> no AdminUser migrated
    assert db_session.query(AdminUser).count() == 0

    hero = db_session.query(HeroSection).one()
    assert hero.resume_file == "resume/test.pdf"
    assert hero.profile_image is None

    media = db_session.query(MediaFile).filter_by(name="resume/test.pdf").one()
    assert bytes(media.content) == pdf_bytes


def test_import_real_data_export_when_present(app_instance, db_session):
    if not DATA_EXPORT_PATH.exists():
        # Production dump is gitignored and tested in local migration environment only.
        return

    counts = import_dump(DATA_EXPORT_PATH, db_session)
    assert counts["hero_sections"] == 1
    assert counts["about_sections"] == 1
    assert counts["skills"] == 33
    assert counts["projects"] == 3
    assert counts["experiences"] == 5
    assert counts["certificates"] == 3
    assert counts["testimonials"] == 3
    assert counts["blog_posts"] == 3
    assert counts["contact_messages"] == 5
    assert counts["social_links"] == 4
    assert counts["seo_settings"] == 1
    assert counts["site_settings"] == 1
    assert counts["services"] == 6
    assert counts["media_files"] == 1
    assert counts["site_visits"] == 24

    for model_cls, table_name in (
        (HeroSection, "hero_sections"),
        (AboutSection, "about_sections"),
        (Skill, "skills"),
        (Project, "projects"),
        (Experience, "experiences"),
        (Certificate, "certificates"),
        (Testimonial, "testimonials"),
        (BlogPost, "blog_posts"),
        (ContactMessage, "contact_messages"),
        (SocialLink, "social_links"),
        (SeoSettings, "seo_settings"),
        (SiteSettings, "site_settings"),
        (Service, "services"),
        (SiteVisit, "site_visits"),
    ):
        assert db_session.query(model_cls).count() == counts[table_name]

    media = db_session.query(MediaFile).filter_by(name="resume/Fuzail_Resume_1.pdf").one()
    raw_bytes = bytes(media.content)
    assert raw_bytes.startswith(b"%PDF-1.4")
    assert len(raw_bytes) > 1000


def test_alembic_revision_ids_fit_varchar_32():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    scripts = ScriptDirectory.from_config(Config(str(alembic_ini)))
    revisions = list(scripts.walk_revisions())
    assert len(revisions) >= 3
    for rev in revisions:
        assert len(rev.revision) <= 32, f"{rev.revision} exceeds PostgreSQL VARCHAR(32)"
