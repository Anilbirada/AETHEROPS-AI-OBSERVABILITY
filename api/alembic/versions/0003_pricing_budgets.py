"""Phase 4 versioned model pricing and workspace budgets.

Revision ID: 0003_pricing_budgets
Revises: 0002_auth_multitenancy
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_pricing_budgets"
down_revision: Union[str, None] = "0002_auth_multitenancy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "model_pricing",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("provider", sa.String(length=60), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("input_cost_per_1k", sa.Float(), nullable=False),
        sa.Column("output_cost_per_1k", sa.Float(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_model_pricing_workspace_id", "model_pricing", ["workspace_id"])
    op.create_index("ix_model_pricing_model", "model_pricing", ["model"])
    op.create_index("ix_model_pricing_lookup", "model_pricing", ["workspace_id", "model", "version"])

    op.create_table(
        "workspace_budgets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, unique=True),
        sa.Column("monthly_limit_usd", sa.Float(), nullable=False),
        sa.Column("alert_threshold_pct", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspace_budgets_workspace_id", "workspace_budgets", ["workspace_id"])


def downgrade() -> None:
    op.drop_table("workspace_budgets")
    op.drop_table("model_pricing")
