"""CLI command to create the initial admin user securely from environment variables."""

import os
import sys

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import hash_password, validate_password_strength
from app.db.session import get_session_factory
from app.models import AdminUser


def create_admin_from_env() -> int:
    """Create admin user from ADMIN_USERNAME and ADMIN_PASSWORD env vars; return exit code."""
    username = (os.getenv("ADMIN_USERNAME") or "").strip()
    password = os.getenv("ADMIN_PASSWORD") or ""

    if not username:
        print("Error: ADMIN_USERNAME environment variable is required.", file=sys.stderr)
        return 1
    if not password:
        print("Error: ADMIN_PASSWORD environment variable is required.", file=sys.stderr)
        return 1

    strength_errors = validate_password_strength(password, username=username, min_length=12)
    if strength_errors:
        print(f"Error: Admin password rejected: {' '.join(strength_errors)}", file=sys.stderr)
        return 1

    try:
        session_factory = get_session_factory()
        with session_factory() as db:
            existing = db.scalar(select(AdminUser).where(AdminUser.username == username))
            if existing is not None:
                print(
                    f"Error: Admin user '{username}' already exists. Refusing to overwrite.",
                    file=sys.stderr,
                )
                return 1

            user = AdminUser(
                username=username,
                password_hash=hash_password(password),
                is_staff=True,
                is_active=True,
            )
            db.add(user)
            db.commit()
            print(f"Admin user '{username}' created successfully.")
            return 0
    except SQLAlchemyError as exc:
        print(f"Error: Database failure creating admin user: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: Unable to create admin user ({type(exc).__name__}).", file=sys.stderr)
        return 1


def main() -> None:
    raise SystemExit(create_admin_from_env())


if __name__ == "__main__":
    main()
