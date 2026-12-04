"""Add footer_tech_stack column to site_settings.

Revision ID: 0002_add_footer_tech_stack
Revises: 0001_initial_schema
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_add_footer_tech_stack"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "site_settings",
        sa.Column(
            "footer_tech_stack",
            sa.String(length=200),
            nullable=False,
            server_default="React · FastAPI · Tailwind CSS",
        ),
    )


def downgrade() -> None:
    op.drop_column("site_settings", "footer_tech_stack")
