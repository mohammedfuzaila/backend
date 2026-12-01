"""SQLAlchemy 2.0 engine, session factory, and FastAPI DB dependency."""

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all portfolio and auth ORM models."""


def build_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy 2.0 engine for PostgreSQL (psycopg v3) or SQLite tests."""
    url = database_url or get_settings().sqlalchemy_database_url
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return lazily initialized global SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return lazily initialized sessionmaker bound to global engine."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)
    return _session_factory


def reset_engine(database_url: str | None = None) -> None:
    """Dispose existing engine and optionally rebind to a new URL (used in tests/scripts)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = build_engine(database_url) if database_url else None
    _session_factory = (
        sessionmaker(bind=_engine, autoflush=False, autocommit=False) if _engine else None
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
