"""Add section_content to site_settings and external media URLs to hero_sections.

Revision ID: 0003_editable_copy_and_external_media
Revises: 0002_add_footer_tech_stack
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_editable_copy_and_external_media"
down_revision: Union[str, Sequence[str], None] = "0002_add_footer_tech_stack"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "site_settings",
        sa.Column(
            "section_content",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "hero_sections",
        sa.Column(
            "external_resume_url",
            sa.String(length=500),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "hero_sections",
        sa.Column(
            "external_video_url",
            sa.String(length=500),
            nullable=False,
            server_default="",
        ),
    )
    op.add_column(
        "hero_sections",
        sa.Column(
            "external_image_url",
            sa.String(length=500),
            nullable=False,
            server_default="",
        ),
    )


def downgrade() -> None:
    op.drop_column("hero_sections", "external_image_url")
    op.drop_column("hero_sections", "external_video_url")
    op.drop_column("hero_sections", "external_resume_url")
    op.drop_column("site_settings", "section_content")
