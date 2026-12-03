"""Phase 6 alert cooldowns, incidents, notification channels and delivery tracking.

Revision ID: 0005_alerts_incidents_notifications
Revises: 0004_ai_analysis_history
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0005_alerts_incidents_notifications"
down_revision: Union[str, None] = "0004_ai_analysis_history"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("alert_rules") as batch_op:
        batch_op.add_column(sa.Column("cooldown_minutes", sa.Integer(), nullable=False, server_default="15"))
        batch_op.add_column(sa.Column("notification_channels", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "notification_channels",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("target", sa.String(length=500), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notification_channels_workspace_id", "notification_channels", ["workspace_id"])

    op.create_table(
        "incidents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("metric_name", sa.String(length=60), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("assigned_to", sa.String(length=160), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("triggered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_incidents_workspace_id", "incidents", ["workspace_id"])
    op.create_index("ix_incidents_rule_id", "incidents", ["rule_id"])
    op.create_index("ix_incidents_status", "incidents", ["status"])
    op.create_index("ix_incidents_triggered_at", "incidents", ["triggered_at"])

    op.create_table(
        "notification_attempts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("incident_id", sa.String(length=36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("channel_id", sa.String(length=36), sa.ForeignKey("notification_channels.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel_type", sa.String(length=32), nullable=False),
        sa.Column("target", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notification_attempts_workspace_id", "notification_attempts", ["workspace_id"])
    op.create_index("ix_notification_attempts_incident_id", "notification_attempts", ["incident_id"])
    op.create_index("ix_notification_attempts_created_at", "notification_attempts", ["created_at"])


def downgrade() -> None:
    op.drop_table("notification_attempts")
    op.drop_table("incidents")
    op.drop_table("notification_channels")
    with op.batch_alter_table("alert_rules") as batch_op:
        batch_op.drop_column("last_triggered_at")
        batch_op.drop_column("notification_channels")
        batch_op.drop_column("cooldown_minutes")
