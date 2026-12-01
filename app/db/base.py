"""SQLAlchemy 2.0 declarative base class."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for all portfolio and auth ORM models."""
