"""Phase 7 evaluation datasets, suites, test cases, results and extended eval_runs.

Revision ID: 0006_evals_and_services
Revises: 0005_alerts_incidents_notifications
Create Date: 2026-12-03
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_evals_and_services"
down_revision: Union[str, None] = "0005_alerts_incidents_notifications"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("eval_runs") as batch_op:
        batch_op.add_column(sa.Column("suite_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("accuracy", sa.Float(), nullable=False, server_default="0.0"))
        batch_op.add_column(sa.Column("relevance", sa.Float(), nullable=False, server_default="0.0"))
        batch_op.add_column(sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0.0"))
        batch_op.add_column(sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0.0"))
        batch_op.create_index("ix_eval_runs_suite_id", ["suite_id"])

    op.create_table(
        "eval_datasets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eval_datasets_workspace_id", "eval_datasets", ["workspace_id"])

    op.create_table(
        "eval_test_cases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("input_prompt", sa.Text(), nullable=False),
        sa.Column("expected_output", sa.Text(), nullable=True),
        sa.Column("context", sa.Text(), nullable=True),
        sa.Column("required_keywords", sa.JSON(), nullable=False),
        sa.Column("forbidden_keywords", sa.JSON(), nullable=False),
        sa.Column("expected_tool", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eval_test_cases_dataset_id", "eval_test_cases", ["dataset_id"])

    op.create_table(
        "eval_suites",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("dataset_id", sa.String(length=36), sa.ForeignKey("eval_datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("evaluator_mode", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_eval_suites_workspace_id", "eval_suites", ["workspace_id"])
    op.create_index("ix_eval_suites_dataset_id", "eval_suites", ["dataset_id"])

    op.create_table(
        "eval_case_results",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_case_id", sa.String(length=36), sa.ForeignKey("eval_test_cases.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actual_output", sa.Text(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("quality", sa.Float(), nullable=False),
        sa.Column("groundedness", sa.Float(), nullable=False),
        sa.Column("safety", sa.Float(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=False),
        sa.Column("relevance", sa.Float(), nullable=False),
        sa.Column("hallucination_detected", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=False),
    )
    op.create_index("ix_eval_case_results_run_id", "eval_case_results", ["run_id"])
    op.create_index("ix_eval_case_results_test_case_id", "eval_case_results", ["test_case_id"])


def downgrade() -> None:
    op.drop_table("eval_case_results")
    op.drop_table("eval_suites")
    op.drop_table("eval_test_cases")
    op.drop_table("eval_datasets")
    with op.batch_alter_table("eval_runs") as batch_op:
        batch_op.drop_index("ix_eval_runs_suite_id")
        batch_op.drop_column("duration_ms")
        batch_op.drop_column("cost_usd")
        batch_op.drop_column("passed_cases")
        batch_op.drop_column("total_cases")
        batch_op.drop_column("relevance")
        batch_op.drop_column("accuracy")
        batch_op.drop_column("suite_id")
