"""Tests for public read endpoints, /api/portfolio/ 60s caching, config guards, sitemap & robots."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    AboutSection,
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


def test_settings_refuses_empty_secret_key_and_wildcard_cors():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, SECRET_KEY="", CORS_ORIGIN="https://fuzailscript.netlify.app")

    s_wildcard = Settings(
        _env_file=None,
        SECRET_KEY="valid-secret-key-for-test-purposes",
        CORS_ORIGIN="*",
        DATABASE_URL="sqlite+pysqlite:///:memory:",
    )
    with pytest.raises(ValueError):
        _ = s_wildcard.cors_origins_list


def test_root_redirect_and_health_endpoint(client: TestClient, admin_headers: dict[str, str]):
    telemetry = getattr(client.app, "_native_telemetry", None)
    if telemetry is not None:
        assert telemetry.enabled() is False

    r_root = client.get("/", follow_redirects=False)
    assert r_root.status_code == 302
    assert r_root.headers["location"] == "/api/"

    r_api = client.get("/api/")
    assert r_api.status_code == 200
    assert "projects" in r_api.json()

    r_health_pub = client.get("/api/health/")
    assert r_health_pub.status_code == 200
    assert r_health_pub.json() == {"status": "ok", "database": "connected"}

    r_health_adm = client.get("/api/health/", headers=admin_headers)
    assert r_health_adm.status_code == 200
    body = r_health_adm.json()
    assert body["has_hero_table"] is True
    assert "tables_found" in body


def test_native_telemetry_stays_disabled_even_with_active_legacy_otel(
    monkeypatch: pytest.MonkeyPatch,
):
    import fastapi
    import opentelemetry._logs as otel_logs

    from app.main import create_app

    class ActiveLegacyProvider:
        pass

    orig_init = fastapi.FastAPI.__init__

    def wrapped_init(self, *args, **kwargs):
        kwargs.pop("telemetry", None)
        return orig_init(self, *args, **kwargs)

    monkeypatch.setattr(fastapi.FastAPI, "__init__", wrapped_init)
    monkeypatch.setattr(otel_logs, "get_logger_provider", lambda: ActiveLegacyProvider())
    monkeypatch.setattr(otel_logs, "get_logger", lambda name: None)

    app = create_app()
    telemetry = getattr(app, "_native_telemetry", None)
    if telemetry is not None:
        assert telemetry.enabled() is False

    with TestClient(app) as tc:
        assert tc.get("/api/robots.txt").status_code == 200
        assert (
            tc.options(
                "/api/seo/",
                headers={
                    "Origin": "https://fuzailscript.netlify.app",
                    "Access-Control-Request-Method": "GET",
                },
            ).status_code
            == 200
        )


def test_singletons_return_204_when_empty_and_200_when_active(
    client: TestClient, db_session: Session
):
    for path in ("/api/hero/", "/api/about/", "/api/seo/", "/api/settings/"):
        resp = client.get(path)
        assert resp.status_code == 204

    db_session.add(HeroSection(name="Fuzail", is_active=True))
    db_session.add(AboutSection(bio_1="Hello", is_active=True))
    db_session.add(SeoSettings(meta_title="Title"))
    db_session.add(SiteSettings(show_hero=True))
    db_session.commit()

    assert client.get("/api/hero/").status_code == 200
    assert client.get("/api/about/").status_code == 200
    assert client.get("/api/seo/").status_code == 200
    assert client.get("/api/settings/").status_code == 200


def test_public_filters_visibility_and_admin_sees_all(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
):
    db_session.add_all(
        [
            Skill(name="Python", category="languages", order=1, is_active=True),
            Skill(name="HiddenSkill", category="backend", order=2, is_active=False),
            Project(
                title="PublicProj",
                description="desc",
                category="saas",
                is_featured=True,
                is_active=True,
            ),
            Project(title="DraftProj", description="desc", category="web", is_active=False),
            Experience(
                type="work",
                role="Engineer",
                company="Onsys",
                duration="2025",
                description="Built",
                is_active=True,
            ),
            Experience(
                type="education",
                role="BSc",
                company="College",
                duration="2023",
                description="Studied",
                is_active=False,
            ),
            BlogPost(
                title="Published Post",
                slug="published-post",
                content="Body",
                category="Backend",
                is_published=True,
            ),
            BlogPost(
                title="Draft Post",
                slug="draft-post",
                content="Draft",
                category="Backend",
                is_published=False,
            ),
            Certificate(title="Cert", issuer="AWS", date="2025", is_active=True),
            Testimonial(name="Ali", role="Lead", message="Great", is_active=True),
            SocialLink(platform="GitHub", url="https://github.com/example", is_active=True),
            Service(title="API Dev", description="FastAPI", is_active=True),
        ]
    )
    db_session.commit()

    assert len(client.get("/api/skills/").json()) == 1
    assert len(client.get("/api/skills/", headers=admin_headers).json()) == 2
    assert len(client.get("/api/skills/?category=languages").json()) == 1
    assert len(client.get("/api/projects/?is_featured=true").json()) == 1
    assert len(client.get("/api/experience/?type=work").json()) == 1
    assert len(client.get("/api/blogs/?is_published=true").json()) == 1
    assert len(client.get("/api/blogs/", headers=admin_headers).json()) == 2

    # Inactive detail hidden from anonymous, visible to admin
    inactive_proj_id = db_session.query(Project).filter_by(title="DraftProj").one().id
    assert client.get(f"/api/projects/{inactive_proj_id}/").status_code == 404
    assert client.get(f"/api/projects/{inactive_proj_id}/", headers=admin_headers).status_code == 200


def test_portfolio_bootstrap_cache_and_invalidation(
    client: TestClient, db_session: Session, admin_headers: dict[str, str]
):
    db_session.add(Skill(name="Python", category="languages", is_active=True))
    db_session.commit()

    r1 = client.get("/api/portfolio/")
    assert r1.status_code == 200
    assert [s["name"] for s in r1.json()["skills"]] == ["Python"]

    # Direct out-of-band DB insert should stay cached for 60s until write endpoint clears cache
    db_session.add(Skill(name="FastAPI", category="backend", is_active=True))
    db_session.commit()
    r2 = client.get("/api/portfolio/")
    assert [s["name"] for s in r2.json()["skills"]] == ["Python"]

    # Admin POST clears portfolio cache immediately
    created = client.post(
        "/api/skills/",
        json={"name": "React", "category": "frontend"},
        headers=admin_headers,
    )
    assert created.status_code == 201

    r3 = client.get("/api/portfolio/")
    names = {s["name"] for s in r3.json()["skills"]}
    assert names == {"Python", "FastAPI", "React"}


def test_sitemap_and_robots_txt(client: TestClient, db_session: Session):
    db_session.add(BlogPost(title="Pub", slug="pub-post", content="c", is_published=True))
    db_session.add(BlogPost(title="Priv", slug="priv-post", content="c", is_published=False))
    db_session.add(Project(title="Active", description="d", is_active=True))
    db_session.commit()

    sitemap = client.get("/api/sitemap.xml")
    assert sitemap.status_code == 200
    assert "application/xml" in sitemap.headers["content-type"]
    assert "https://fuzailscript.netlify.app/blog/pub-post" in sitemap.text
    assert "priv-post" not in sitemap.text

    robots = client.get("/api/robots.txt")
    assert robots.status_code == 200
    assert "Disallow: /admin" in robots.text
    assert "Sitemap: https://fuzailscript.netlify.app/api/sitemap.xml" in robots.text
