"""Tests for JWT authentication, rotation/blacklisting, logout, change-password, and lockout."""

import logging

import jwt
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.models import AdminUser, RefreshToken


def test_login_success_returns_access_and_refresh_tokens(client: TestClient, admin_user: AdminUser):
    resp = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "StrongAdminPass123!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"access", "refresh"}

    secret = get_settings().SECRET_KEY
    access_claims = jwt.decode(body["access"], secret, algorithms=["HS256"])
    refresh_claims = jwt.decode(body["refresh"], secret, algorithms=["HS256"])
    assert access_claims["token_type"] == "access"
    assert access_claims["exp"] - access_claims["iat"] == 24 * 3600
    assert refresh_claims["token_type"] == "refresh"
    assert refresh_claims["exp"] - refresh_claims["iat"] == 7 * 86400


def test_login_generic_error_for_unknown_user_and_wrong_password(
    client: TestClient, admin_user: AdminUser
):
    bad_user = client.post(
        "/api/auth/login/",
        json={"username": "does_not_exist", "password": "SomeRandomPassword123!"},
    )
    bad_pw = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "WrongPassword123!"},
    )
    assert bad_user.status_code == 401
    assert bad_pw.status_code == 401
    assert bad_user.json() == bad_pw.json()


def test_login_rate_limits_after_5_failed_attempts_per_ip_and_username(
    client: TestClient, admin_user: AdminUser
):
    for i in range(5):
        resp = client.post(
            "/api/auth/login/",
            json={"username": "testadmin", "password": f"wrong-pass-{i}"},
            headers={"X-Forwarded-For": "198.51.100.10"},
        )
        assert resp.status_code == 401

    # 6th attempt from same IP -> 429
    blocked_same_ip = client.post(
        "/api/auth/login/",
        json={"username": "other_user", "password": "wrong"},
        headers={"X-Forwarded-For": "198.51.100.10"},
    )
    assert blocked_same_ip.status_code == 429

    # Even from a different IP, same target username is blocked after 5 failures -> 429
    blocked_same_user = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "StrongAdminPass123!"},
        headers={"X-Forwarded-For": "198.51.100.99"},
    )
    assert blocked_same_user.status_code == 429


def test_login_does_not_log_request_body(client: TestClient, admin_user: AdminUser, caplog):
    secret_pw = "StrongAdminPass123!"
    with caplog.at_level(logging.DEBUG):
        resp = client.post(
            "/api/auth/login/",
            json={"username": "testadmin", "password": secret_pw},
        )
        assert resp.status_code == 200
        bad = client.post("/api/auth/login/", json={"username": "", "password": ""})
        assert bad.status_code == 400
    assert secret_pw not in caplog.text


def test_refresh_rotates_and_blacklists_previous_token(
    client: TestClient, admin_user: AdminUser, db_session
):
    login_resp = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "StrongAdminPass123!"},
    ).json()
    first_refresh = login_resp["refresh"]

    r1 = client.post("/api/auth/refresh/", json={"refresh": first_refresh})
    assert r1.status_code == 200
    rotated_body = r1.json()
    assert rotated_body["refresh"] != first_refresh

    # Old refresh token must now be blacklisted
    r2 = client.post("/api/auth/refresh/", json={"refresh": first_refresh})
    assert r2.status_code == 401

    # Verify DB row shows blacklisted=True for old jti
    old_jti = jwt.decode(first_refresh, get_settings().SECRET_KEY, algorithms=["HS256"])["jti"]
    db_row = db_session.query(RefreshToken).filter_by(jti=old_jti).one()
    assert db_row.is_blacklisted is True


def test_logout_blacklists_refresh_token_and_allows_empty(
    client: TestClient, admin_user: AdminUser
):
    empty_logout = client.post("/api/auth/logout/", json={})
    assert empty_logout.status_code == 200
    assert empty_logout.json() == {"status": "logged_out"}

    login_data = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "StrongAdminPass123!"},
    ).json()
    resp = client.post("/api/auth/logout/", json={"refresh": login_data["refresh"]})
    assert resp.status_code == 200
    assert resp.json() == {"status": "logged_out"}

    # Reusing logged-out refresh token must fail
    refresh_after = client.post("/api/auth/refresh/", json={"refresh": login_data["refresh"]})
    assert refresh_after.status_code == 401

    # Repeating logout with already blacklisted token returns 400 matching Django
    repeat_logout = client.post("/api/auth/logout/", json={"refresh": login_data["refresh"]})
    assert repeat_logout.status_code == 400


def test_change_password_requires_admin_and_updates_password(
    client: TestClient, admin_user: AdminUser
):
    unauth = client.post(
        "/api/auth/change-password/",
        json={"current_password": "StrongAdminPass123!", "new_password": "EvenStrongerPassword99!"},
    )
    assert unauth.status_code == 401

    login_data = client.post(
        "/api/auth/login/",
        json={"username": "testadmin", "password": "StrongAdminPass123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login_data['access']}"}

    wrong_curr = client.post(
        "/api/auth/change-password/",
        json={"current_password": "nope", "new_password": "EvenStrongerPassword99!"},
        headers=headers,
    )
    assert wrong_curr.status_code == 400

    weak_new = client.post(
        "/api/auth/change-password/",
        json={"current_password": "StrongAdminPass123!", "new_password": "123"},
        headers=headers,
    )
    assert weak_new.status_code == 400

    ok = client.post(
        "/api/auth/change-password/",
        json={"current_password": "StrongAdminPass123!", "new_password": "EvenStrongerPassword99!"},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json() == {"status": "password_updated"}

    # New password works, old password fails
    assert (
        client.post(
            "/api/auth/login/",
            json={"username": "testadmin", "password": "EvenStrongerPassword99!"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/login/",
            json={"username": "testadmin", "password": "StrongAdminPass123!"},
        ).status_code
        == 401
    )
