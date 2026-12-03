"""Background assets and slideshow configuration tables.

Revision ID: 0008_background_system
Revises: 0007_realtime_alerts_notifications
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0008_background_system"
down_revision: Union[str, None] = "0007_realtime_alerts_notifications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "background_assets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("image_url", sa.String(length=500), nullable=False),
        sa.Column("asset_type", sa.String(length=24), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("assigned_page", sa.String(length=60), nullable=False),
        sa.Column("animation_type", sa.String(length=32), nullable=False),
        sa.Column("transition_duration_ms", sa.Integer(), nullable=False),
        sa.Column("overlay_opacity", sa.Float(), nullable=False),
        sa.Column("blur_px", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_background_assets_display_order", "background_assets", ["display_order"])
    op.create_index("ix_background_assets_is_active", "background_assets", ["is_active"])

    op.create_table(
        "background_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slideshow_duration_ms", sa.Integer(), nullable=False),
        sa.Column("transition_speed_ms", sa.Integer(), nullable=False),
        sa.Column("overlay_opacity", sa.Float(), nullable=False),
        sa.Column("blur_intensity_px", sa.Integer(), nullable=False),
        sa.Column("animations_enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("background_configs")
    op.drop_table("background_assets")
