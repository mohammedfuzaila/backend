"""Tests for contact form, honeypot, rate limits, analytics tracking, stats, and admin CRUD."""

import json
import smtplib

from fastapi.testclient import TestClient

from app.models import ContactMessage


def test_contact_honeypot_silently_ignores_spam(client: TestClient, db_session):
    resp = client.post(
        "/api/contact/",
        json={
            "name": "Bot",
            "email": "bot@spam.example",
            "subject": "Buy links",
            "message": "Spam",
            "website": "http://spam.example",
        },
    )
    assert resp.status_code == 201
    assert resp.json() == {"status": "received"}
    assert db_session.query(ContactMessage).count() == 0


def test_contact_submission_saves_dispatches_email_and_rate_limits(
    client: TestClient, db_session, monkeypatch, admin_headers: dict[str, str]
):
    sent_messages: list = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, user, pw):
            pass

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setenv("EMAIL_HOST_USER", "sender@example.com")
    monkeypatch.setenv("EMAIL_HOST_PASSWORD", "fake-smtp-pass")
    monkeypatch.setenv("RECIPIENT_EMAIL", "owner@example.com")
    from app.core.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    payload = {
        "name": "Recruiter",
        "email": "recruiter@example.com",
        "subject": "Interview",
        "message": "Let us talk.",
    }
    resp = client.post("/api/contact/", json=payload, headers={"X-Forwarded-For": "203.0.113.5"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Recruiter"
    assert body["is_read"] is False
    assert len(sent_messages) == 1

    # 4 more within the hour succeed, 6th hits 5/hour rate limit
    for _ in range(4):
        assert (
            client.post(
                "/api/contact/",
                json=payload,
                headers={"X-Forwarded-For": "203.0.113.5"},
            ).status_code
            == 201
        )
    limited = client.post(
        "/api/contact/",
        json=payload,
        headers={"X-Forwarded-For": "203.0.113.5"},
    )
    assert limited.status_code == 429

    # Admin message read & list
    msg_id = body["id"]
    assert client.get("/api/contact/").status_code == 401
    assert len(client.get("/api/contact/", headers=admin_headers).json()) == 5
    read_resp = client.patch(f"/api/admin/messages/{msg_id}/read/", headers=admin_headers)
    assert read_resp.status_code == 200
    assert read_resp.json() == {"status": "marked as read"}


def test_contact_dispatches_via_resend_when_api_key_set(
    client: TestClient, monkeypatch
):
    captured: list[dict] = []

    class FakeResponse:
        def raise_for_status(self):
            pass

    def fake_post(url, *, headers=None, json=None, timeout=10):
        captured.append({"url": url, "headers": headers, "json": json})
        return FakeResponse()

    import httpx

    from app.core.config import get_settings

    monkeypatch.setenv("RESEND_API_KEY", "re_test_fake_key_123")
    monkeypatch.setenv("RESEND_FROM_EMAIL", "Portfolio Contact <onboarding@resend.dev>")
    monkeypatch.setenv("RECIPIENT_EMAIL", "owner@example.com")
    get_settings.cache_clear()
    monkeypatch.setattr(httpx, "post", fake_post)

    resp = client.post(
        "/api/contact/",
        json={
            "name": "Hiring Manager",
            "email": "hm@example.com",
            "subject": "Role",
            "message": "Interested in chatting.",
        },
        headers={"X-Forwarded-For": "203.0.113.8"},
    )
    assert resp.status_code == 201
    assert len(captured) == 1
    assert captured[0]["url"] == "https://api.resend.com/emails"
    assert captured[0]["headers"]["Authorization"] == "Bearer re_test_fake_key_123"
    assert captured[0]["json"]["to"] == ["owner@example.com"]
    assert captured[0]["json"]["reply_to"] == "hm@example.com"


def test_visit_and_track_events_plus_admin_stats(
    client: TestClient, admin_headers: dict[str, str]
):
    assert client.post("/api/track/", json={"event_type": ""}).status_code == 400
    assert (
        client.post(
            "/api/track/",
            json={"event_type": "project_open", "label": "TokenX", "target_id": 1},
            headers={"X-Forwarded-For": "203.0.113.7"},
        ).status_code
        == 200
    )

    # 30 visits/hour limit shared per IP
    for _ in range(29):
        r = client.post(
            "/api/visit/",
            json={"path": "/", "referrer": "https://github.com/test"},
            headers={"X-Forwarded-For": "203.0.113.7"},
        )
        assert r.status_code == 200

    throttled = client.post(
        "/api/visit/",
        json={"path": "/"},
        headers={"X-Forwarded-For": "203.0.113.7"},
    )
    assert throttled.status_code == 429

    assert client.get("/api/admin/stats/").status_code == 401
    stats = client.get("/api/admin/stats/", headers=admin_headers).json()
    assert stats["total_visits"] == 29
    assert stats["project_clicks"] == 1
    assert len(stats["chartData"]) == 6
    assert stats["top_projects"] == [{"label": "TokenX", "clicks": 1}]


def test_admin_crud_singletons_and_multipart_collections(
    client: TestClient, admin_headers: dict[str, str]
):
    # Anonymous cannot write
    assert client.patch("/api/hero/", json={"name": "Hack"}).status_code == 401
    assert client.post("/api/skills/", json={"name": "Go", "category": "backend"}).status_code == 401

    # Hero multipart with JSON string impact_metrics
    hero_resp = client.patch(
        "/api/hero/",
        data={
            "name": "Fuzail Dev",
            "impact_metrics": json.dumps([{"value": "99%", "label": "Uptime"}]),
            "show_open_to_work": "false",
        },
        headers=admin_headers,
    )
    assert hero_resp.status_code == 200
    assert hero_resp.json()["name"] == "Fuzail Dev"
    assert hero_resp.json()["show_open_to_work"] is False
    assert hero_resp.json()["impact_metrics"] == [{"value": "99%", "label": "Uptime"}]

    # Skill custom categories + bulk category rename
    custom_skill = client.post(
        "/api/skills/",
        json={"name": "AWS Lambda", "category": "Cloud & AWS", "level": 88},
        headers=admin_headers,
    )
    assert custom_skill.status_code == 201
    assert custom_skill.json()["category"] == "Cloud & AWS"

    blank_skill_cat = client.post(
        "/api/skills/",
        json={"name": "BadCat", "category": "   "},
        headers=admin_headers,
    )
    assert blank_skill_cat.status_code == 400

    renamed_skill_cat = client.post(
        "/api/skills/rename-category/",
        json={"old_category": "Cloud & AWS", "new_category": "Cloud Native"},
        headers=admin_headers,
    )
    assert renamed_skill_cat.status_code == 200
    assert renamed_skill_cat.json()["updated_count"] == 1
    assert client.get(f"/api/skills/{custom_skill.json()['id']}/").json()["category"] == "Cloud Native"

    # Experience type choice validator still rejects unknown types, while Project allows custom categories
    bad_exp_type = client.post(
        "/api/experience/",
        json={
            "type": "invalid_type",
            "role": "Dev",
            "company": "Acme",
            "duration": "2026",
            "description": "desc",
        },
        headers=admin_headers,
    )
    assert bad_exp_type.status_code == 400

    proj = client.post(
        "/api/projects/",
        data={
            "title": "TokenX",
            "description": "Queue SaaS",
            "tech_tags": json.dumps(["FastAPI", "React"]),
            "category": "AI Agents",
        },
        headers=admin_headers,
    )
    assert proj.status_code == 201
    assert proj.json()["category"] == "AI Agents"
    proj_id = proj.json()["id"]

    renamed_proj_cat = client.post(
        "/api/projects/rename-category/",
        json={"old_category": "AI Agents", "new_category": "saas"},
        headers=admin_headers,
    )
    assert renamed_proj_cat.status_code == 200
    assert renamed_proj_cat.json()["updated_count"] == 1

    patched = client.patch(
        f"/api/projects/{proj_id}/",
        data={"order": "3", "is_featured": "true"},
        headers=admin_headers,
    )
    assert patched.status_code == 200
    assert patched.json()["order"] == 3
    assert patched.json()["is_featured"] is True

    # Blog unique slug validation -> 400
    b1 = client.post(
        "/api/blogs/",
        json={"title": "B1", "slug": "same-slug", "content": "text"},
        headers=admin_headers,
    )
    assert b1.status_code == 201
    b2 = client.post(
        "/api/blogs/",
        json={"title": "B2", "slug": "same-slug", "content": "text"},
        headers=admin_headers,
    )
    assert b2.status_code == 400

    deleted = client.delete(f"/api/projects/{proj_id}/", headers=admin_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{proj_id}/", headers=admin_headers).status_code == 404

    # Settings updates editable footer_tech_stack & section_content
    settings_resp = client.patch(
        "/api/settings/",
        json={
            "footer_tech_stack": "React · FastAPI · Neon · Tailwind",
            "section_content": {
                "brand_name": "fuzaildev",
                "skills_title": "Core Stack",
            },
        },
        headers=admin_headers,
    )
    assert settings_resp.status_code == 200
    assert settings_resp.json()["footer_tech_stack"] == "React · FastAPI · Neon · Tailwind"
    assert settings_resp.json()["section_content"] == {
        "brand_name": "fuzaildev",
        "skills_title": "Core Stack",
    }

    # Hero external CDN URLs override media URLs & validate unsafe scheme
    bad_ext_hero = client.patch(
        "/api/hero/",
        json={"external_video_url": "javascript:alert(1)"},
        headers=admin_headers,
    )
    assert bad_ext_hero.status_code == 400

    ext_hero = client.patch(
        "/api/hero/",
        json={
            "external_video_url": "https://cdn.example.com/intro.mp4",
            "external_resume_url": "https://cdn.example.com/resume.pdf",
        },
        headers=admin_headers,
    )
    assert ext_hero.status_code == 200
    assert ext_hero.json()["video_file_url"] == "https://cdn.example.com/intro.mp4"
    assert ext_hero.json()["resume_file_url"] == "https://cdn.example.com/resume.pdf"

    # Admin bulk message actions + JSON backup restore
    for idx in range(2):
        client.post(
            "/api/contact/",
            json={
                "name": f"Sender {idx}",
                "email": f"s{idx}@example.com",
                "subject": "Hi",
                "message": "Bulk test message",
            },
        )
    all_msgs = client.get("/api/contact/", headers=admin_headers).json()
    assert len(all_msgs) >= 2
    assert client.post("/api/admin/messages/mark-all-read/", headers=admin_headers).json()["updated_count"] >= 2
    bulk_del = client.post(
        "/api/admin/messages/bulk-delete/",
        json={"ids": [m["id"] for m in all_msgs[:2]]},
        headers=admin_headers,
    )
    assert bulk_del.status_code == 200
    assert bulk_del.json()["deleted_count"] == 2

    restore_resp = client.post(
        "/api/admin/backup/restore/",
        json={
            "settings": {"footer_tech_stack": "Restored Stack"},
            "skills": [{"name": "Docker", "category": "Containers", "level": 85}],
        },
        headers=admin_headers,
    )
    assert restore_resp.status_code == 200
    assert "settings" in restore_resp.json()["restored_sections"]
    assert restore_resp.json()["created"] >= 1
    assert client.get("/api/settings/").json()["footer_tech_stack"] == "Restored Stack"

    # Resource image clear via empty string
    img_proj = client.post(
        "/api/projects/",
        files={"image": ("shot.png", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "image/png")},
        data={"title": "With Image", "description": "desc", "category": "web"},
        headers=admin_headers,
    )
    assert img_proj.status_code == 201
    assert img_proj.json()["image_url"] is not None
    cleared_proj = client.patch(
        f"/api/projects/{img_proj.json()['id']}/",
        data={"image": ""},
        headers=admin_headers,
    )
    assert cleared_proj.status_code == 200
    assert cleared_proj.json()["image_url"] is None
