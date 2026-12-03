"""Initial Phase 1 schema for events, alert_rules, and eval_runs.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=True),
        sa.Column("span_id", sa.String(length=64), nullable=True),
        sa.Column("parent_span_id", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True, unique=True),
        sa.Column("service", sa.String(length=120), nullable=False),
        sa.Column("application", sa.String(length=120), nullable=True),
        sa.Column("environment", sa.String(length=40), nullable=False),
        sa.Column("provider", sa.String(length=60), nullable=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=True),
        sa.Column("completion", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=False),
    )
    op.create_index("ix_events_timestamp", "events", ["timestamp"])
    op.create_index("ix_events_trace_id", "events", ["trace_id"])
    op.create_index("ix_events_span_id", "events", ["span_id"])
    op.create_index("ix_events_service", "events", ["service"])
    op.create_index("ix_events_application", "events", ["application"])
    op.create_index("ix_events_provider", "events", ["provider"])
    op.create_index("ix_events_kind", "events", ["kind"])
    op.create_index("ix_events_model", "events", ["model"])
    op.create_index("ix_events_status", "events", ["status"])
    op.create_index("ix_events_service_ts", "events", ["service", "timestamp"])
    op.create_index("ix_events_model_ts", "events", ["model", "timestamp"])
    op.create_index("ix_events_status_ts", "events", ["status", "timestamp"])
    op.create_index("ix_events_env_ts", "events", ["environment", "timestamp"])

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=True),
        sa.Column("metric", sa.String(length=60), nullable=False),
        sa.Column("condition", sa.String(length=16), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "eval_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("suite", sa.String(length=160), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("quality", sa.Float(), nullable=False),
        sa.Column("groundedness", sa.Float(), nullable=False),
        sa.Column("safety", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("eval_runs")
    op.drop_table("alert_rules")
    op.drop_index("ix_events_env_ts", table_name="events")
    op.drop_index("ix_events_status_ts", table_name="events")
    op.drop_index("ix_events_model_ts", table_name="events")
    op.drop_index("ix_events_service_ts", table_name="events")
    op.drop_index("ix_events_status", table_name="events")
    op.drop_index("ix_events_model", table_name="events")
    op.drop_index("ix_events_kind", table_name="events")
    op.drop_index("ix_events_provider", table_name="events")
    op.drop_index("ix_events_application", table_name="events")
    op.drop_index("ix_events_service", table_name="events")
    op.drop_index("ix_events_span_id", table_name="events")
    op.drop_index("ix_events_trace_id", table_name="events")
    op.drop_index("ix_events_timestamp", table_name="events")
    op.drop_table("events")
