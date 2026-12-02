"""Shared pytest fixtures for FastAPI portfolio backend tests."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

# Ensure test env is valid before app.config is loaded.
os.environ.setdefault("SECRET_KEY", "pytest-super-secret-signing-key-32-chars-min")
os.environ.setdefault("CORS_ORIGIN", "https://fuzailscript.netlify.app")
os.environ.setdefault("FRONTEND_URL", "https://fuzailscript.netlify.app")
os.environ.setdefault("TESTING", "True")
os.environ.setdefault("DEBUG", "True")

from app.core.cache import clear_portfolio_cache
from app.core.config import get_settings
from app.core.rate_limit import failed_login_limiter, limiter
from app.core.security import create_access_token, hash_password
from app.db.session import Base, get_engine, get_session_factory, reset_engine
from app.main import create_app
from app.models import AdminUser


@pytest.fixture()
def test_db_url(tmp_path: Path) -> str:
    db_file = tmp_path / "test_portfolio.sqlite3"
    return f"sqlite+pysqlite:///{db_file.as_posix()}"


@pytest.fixture()
def app_instance(test_db_url: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("SECRET_KEY", "pytest-super-secret-signing-key-32-chars-min")
    monkeypatch.setenv("CORS_ORIGIN", "https://fuzailscript.netlify.app")
    monkeypatch.setenv("FRONTEND_URL", "https://fuzailscript.netlify.app")
    monkeypatch.setenv("TESTING", "True")
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.setenv("EMAIL_HOST_USER", "")
    monkeypatch.setenv("EMAIL_HOST_PASSWORD", "")
    monkeypatch.setenv("RESEND_API_KEY", "")

    get_settings.cache_clear()
    reset_engine(test_db_url)
    Base.metadata.create_all(bind=get_engine())
    clear_portfolio_cache()
    failed_login_limiter.reset()
    limiter._storage.reset()

    application = create_app()
    yield application

    clear_portfolio_cache()
    failed_login_limiter.reset()
    limiter._storage.reset()
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture()
def client(app_instance) -> Generator[TestClient, None, None]:
    with TestClient(app_instance) as test_client:
        yield test_client


@pytest.fixture()
def db_session(app_instance) -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def admin_user(db_session: Session) -> AdminUser:
    user = AdminUser(
        username="testadmin",
        password_hash=hash_password("StrongAdminPass123!"),
        is_staff=True,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def admin_headers(admin_user: AdminUser) -> dict[str, str]:
    token = create_access_token(admin_user.id, admin_user.username)
    return {"Authorization": f"Bearer {token}"}
