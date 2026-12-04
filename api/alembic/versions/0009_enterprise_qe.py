"""Enterprise Quality Engineering and Application Monitoring tables.

Revision ID: 0009_enterprise_qe
Revises: 0008_background_system
Create Date: 2026-12-04
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0009_enterprise_qe"
down_revision: Union[str, None] = "0008_background_system"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "qe_applications",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("app_type", sa.String(length=48), nullable=False, server_default="web"),
        sa.Column("base_url", sa.String(length=512), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False, server_default="staging"),
        sa.Column("tech_stack", sa.String(length=240), nullable=True),
        sa.Column("owner", sa.String(length=160), nullable=True),
        sa.Column("repo_url", sa.String(length=512), nullable=True),
        sa.Column("api_config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("testing_config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("monitoring_config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("allow_destructive_prod", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("health_status", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_applications_workspace_id", "qe_applications", ["workspace_id"])
    op.create_index("ix_qe_applications_name", "qe_applications", ["name"])

    op.create_table(
        "qe_test_projects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("plan_summary", sa.Text(), nullable=True),
        sa.Column("lead_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_test_projects_workspace_id", "qe_test_projects", ["workspace_id"])

    op.create_table(
        "qe_test_suites",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("qe_test_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("suite_type", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("module", sa.String(length=120), nullable=False, server_default="General"),
        sa.Column("target_url", sa.String(length=512), nullable=True),
        sa.Column("schedule_cron", sa.String(length=64), nullable=True),
        sa.Column("config_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_test_suites_workspace_id", "qe_test_suites", ["workspace_id"])

    op.create_table(
        "qe_test_cases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("suite_id", sa.String(length=36), sa.ForeignKey("qe_test_suites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("module", sa.String(length=120), nullable=False),
        sa.Column("scenario", sa.String(length=240), nullable=False),
        sa.Column("steps_json", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("expected_result", sa.Text(), nullable=False),
        sa.Column("actual_result", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="NOT TESTED"),
        sa.Column("priority", sa.String(length=16), nullable=False, server_default="P1"),
        sa.Column("automation_type", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("request_spec", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("assigned_to", sa.String(length=255), nullable=True),
        sa.Column("attachments", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("last_executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_test_cases_suite_id", "qe_test_cases", ["suite_id"])
    op.create_index("ix_qe_test_cases_workspace_id", "qe_test_cases", ["workspace_id"])

    op.create_table(
        "qe_test_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("suite_id", sa.String(length=36), sa.ForeignKey("qe_test_suites.id", ondelete="SET NULL"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("run_type", sa.String(length=32), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("browser", sa.String(length=64), nullable=True),
        sa.Column("viewport", sa.String(length=32), nullable=True),
        sa.Column("total_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blocked_cases", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pass_rate", sa.Float(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("console_errors", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("network_failures", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("screenshots", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("execution_logs", sa.Text(), nullable=True),
        sa.Column("triggered_by", sa.String(length=255), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_qe_test_runs_workspace_id", "qe_test_runs", ["workspace_id"])

    op.create_table(
        "qe_test_results",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("qe_test_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("test_case_id", sa.String(length=36), sa.ForeignKey("qe_test_cases.id", ondelete="SET NULL"), nullable=True),
        sa.Column("case_code", sa.String(length=32), nullable=False),
        sa.Column("scenario", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("actual_result", sa.Text(), nullable=False),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("evidence_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_test_results_run_id", "qe_test_results", ["run_id"])

    op.create_table(
        "qe_defects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("module", sa.String(length=120), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=8), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("browser", sa.String(length=64), nullable=True),
        sa.Column("affected_page", sa.String(length=255), nullable=True),
        sa.Column("steps_to_reproduce", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("expected_result", sa.Text(), nullable=True),
        sa.Column("actual_result", sa.Text(), nullable=True),
        sa.Column("screenshots", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("api_response", sa.Text(), nullable=True),
        sa.Column("trace_id", sa.String(length=64), nullable=True),
        sa.Column("related_logs", sa.Text(), nullable=True),
        sa.Column("assigned_to", sa.String(length=255), nullable=True),
        sa.Column("root_cause_analysis", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("resolution_details", sa.Text(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_qe_defects_workspace_id", "qe_defects", ["workspace_id"])
    op.create_index("ix_qe_defects_code", "qe_defects", ["code"])

    op.create_table(
        "qe_defect_comments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("defect_id", sa.String(length=36), sa.ForeignKey("qe_defects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author", sa.String(length=255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_defect_comments_defect_id", "qe_defect_comments", ["defect_id"])

    op.create_table(
        "qe_fix_proposals",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("defect_id", sa.String(length=36), sa.ForeignKey("qe_defects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_file", sa.String(length=255), nullable=False),
        sa.Column("branch_name", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("proposed_patch", sa.Text(), nullable=False),
        sa.Column("verification_plan", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_approval"),
        sa.Column("approved_by", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_fix_proposals_defect_id", "qe_fix_proposals", ["defect_id"])

    op.create_table(
        "qe_perf_runs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("test_type", sa.String(length=32), nullable=False),
        sa.Column("target_url", sa.String(length=512), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("virtual_users", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("total_requests", sa.Integer(), nullable=False),
        sa.Column("failed_requests", sa.Integer(), nullable=False),
        sa.Column("rps", sa.Float(), nullable=False),
        sa.Column("avg_ms", sa.Float(), nullable=False),
        sa.Column("p50_ms", sa.Float(), nullable=False),
        sa.Column("p95_ms", sa.Float(), nullable=False),
        sa.Column("p99_ms", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_perf_runs_workspace_id", "qe_perf_runs", ["workspace_id"])

    op.create_table(
        "qe_security_scans",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_url", sa.String(length=512), nullable=False),
        sa.Column("environment", sa.String(length=32), nullable=False),
        sa.Column("scan_profile", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("total_findings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("critical_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("high_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_security_scans_workspace_id", "qe_security_scans", ["workspace_id"])

    op.create_table(
        "qe_security_findings",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("scan_id", sa.String(length=36), sa.ForeignKey("qe_security_scans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("remediation", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="open"),
    )
    op.create_index("ix_qe_security_findings_scan_id", "qe_security_findings", ["scan_id"])

    op.create_table(
        "qe_releases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=48), nullable=False),
        sa.Column("min_pass_rate", sa.Float(), nullable=False, server_default="95"),
        sa.Column("block_on_p0_p1", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("block_on_critical_sec", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("gate_ready", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("gate_reasons", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("approved_by", sa.String(length=255), nullable=True),
        sa.Column("rollback_plan", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_releases_workspace_id", "qe_releases", ["workspace_id"])

    op.create_table(
        "qe_slo_targets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("availability_target", sa.Float(), nullable=False, server_default="99.5"),
        sa.Column("success_rate_target", sa.Float(), nullable=False, server_default="98.0"),
        sa.Column("p95_latency_target_ms", sa.Float(), nullable=False, server_default="1500.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_qe_slo_targets_workspace_id", "qe_slo_targets", ["workspace_id"])

    op.create_table(
        "app_rum_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("workspace_id", sa.String(length=36), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True),
        sa.Column("application_id", sa.String(length=36), sa.ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("page_url", sa.String(length=512), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("lcp_ms", sa.Float(), nullable=True),
        sa.Column("cls_score", sa.Float(), nullable=True),
        sa.Column("inp_ms", sa.Float(), nullable=True),
        sa.Column("load_time_ms", sa.Float(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("browser", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_app_rum_events_workspace_id", "app_rum_events", ["workspace_id"])
    op.create_index("ix_app_rum_events_event_type", "app_rum_events", ["event_type"])


def downgrade() -> None:
    for tbl in [
        "app_rum_events",
        "qe_slo_targets",
        "qe_releases",
        "qe_security_findings",
        "qe_security_scans",
        "qe_perf_runs",
        "qe_fix_proposals",
        "qe_defect_comments",
        "qe_defects",
        "qe_test_results",
        "qe_test_runs",
        "qe_test_cases",
        "qe_test_suites",
        "qe_test_projects",
        "qe_applications",
    ]:
        op.drop_table(tbl)
