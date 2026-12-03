"""Real-time in-app notifications, incident enrichment, and rule scoping.

Revision ID: 0007_realtime_alerts_notifications
Revises: 0006_evals_and_services
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0007_realtime_alerts_notifications"
down_revision: Union[str, None] = "0006_evals_and_services"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("alert_rules") as batch_op:
        batch_op.add_column(sa.Column("application", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("model", sa.String(length=120), nullable=True))

    with op.batch_alter_table("incidents") as batch_op:
        batch_op.add_column(sa.Column("dedup_key", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("affected_application", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("affected_service", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("affected_model", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("evidence", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("recommended_actions", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("related_trace_id", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("related_eval_run_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("muted", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("ai_explanation", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("comments", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("audit_history", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.create_index("ix_incidents_dedup_key", ["dedup_key"])

    op.create_table(
        "in_app_notifications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("incident_id", sa.String(length=36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("rule_id", sa.Integer(), sa.ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("affected_application", sa.String(length=120), nullable=True),
        sa.Column("affected_service", sa.String(length=120), nullable=True),
        sa.Column("affected_model", sa.String(length=120), nullable=True),
        sa.Column("metric_name", sa.String(length=60), nullable=False),
        sa.Column("observed_value", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("recommended_actions", sa.JSON(), nullable=False),
        sa.Column("related_trace_id", sa.String(length=64), nullable=True),
        sa.Column("related_eval_run_id", sa.Integer(), nullable=True),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_test", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_in_app_notifications_workspace_id", "in_app_notifications", ["workspace_id"])
    op.create_index("ix_in_app_notifications_incident_id", "in_app_notifications", ["incident_id"])
    op.create_index("ix_in_app_notifications_status", "in_app_notifications", ["status"])
    op.create_index("ix_in_app_notifications_created_at", "in_app_notifications", ["created_at"])


def downgrade() -> None:
    op.drop_table("in_app_notifications")
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_index("ix_incidents_dedup_key")
        for col in [
            "audit_history", "comments", "ai_explanation", "muted", "snoozed_until",
            "related_eval_run_id", "related_trace_id", "recommended_actions", "evidence",
            "affected_model", "affected_service", "affected_application", "dedup_key",
        ]:
            batch_op.drop_column(col)
    with op.batch_alter_table("alert_rules") as batch_op:
        batch_op.drop_column("model")
        batch_op.drop_column("application")
