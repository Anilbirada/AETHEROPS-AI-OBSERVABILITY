import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class QeApplication(Base):
    __tablename__ = "qe_applications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160), index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    app_type: Mapped[str] = mapped_column(String(48), default="web")  # web|mobile|rest_api|backend|microservice|ai_llm|rag|agentic
    base_url: Mapped[str] = mapped_column(String(512))
    environment: Mapped[str] = mapped_column(String(32), default="staging")  # development|staging|production
    tech_stack: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    owner: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    repo_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    api_config: Mapped[dict] = mapped_column(JSON, default=dict)
    testing_config: Mapped[dict] = mapped_column(JSON, default=dict)
    monitoring_config: Mapped[dict] = mapped_column(JSON, default=dict)
    allow_destructive_prod: Mapped[bool] = mapped_column(Boolean, default=False)
    health_status: Mapped[str] = mapped_column(String(32), default="unknown")  # healthy|degraded|critical|unknown|maintenance
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeTestProject(Base):
    __tablename__ = "qe_test_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    plan_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lead_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeTestSuite(Base):
    __tablename__ = "qe_test_suites"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_test_projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    suite_type: Mapped[str] = mapped_column(String(32), default="manual")  # manual|automated_api|automated_ui|pytest|ai_eval|regression
    module: Mapped[str] = mapped_column(String(120), default="General")
    target_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    schedule_cron: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeTestCase(Base):
    __tablename__ = "qe_test_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    suite_id: Mapped[str] = mapped_column(ForeignKey("qe_test_suites.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(32), default="TC-001")
    module: Mapped[str] = mapped_column(String(120), default="General")
    scenario: Mapped[str] = mapped_column(String(240))
    steps_json: Mapped[list] = mapped_column(JSON, default=list)
    expected_result: Mapped[str] = mapped_column(Text)
    actual_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="NOT TESTED")  # PASS|FAIL|BLOCKED|NOT TESTED
    priority: Mapped[str] = mapped_column(String(16), default="P1")
    automation_type: Mapped[str] = mapped_column(String(32), default="manual")  # manual|http_check|playwright|pytest
    request_spec: Mapped[dict] = mapped_column(JSON, default=dict)  # method, path, expected_status, payload
    assigned_to: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attachments: Mapped[list] = mapped_column(JSON, default=list)
    last_executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeTestRun(Base):
    __tablename__ = "qe_test_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    suite_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_test_suites.id", ondelete="SET NULL"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    run_type: Mapped[str] = mapped_column(String(32), default="automated")  # manual_browser|automated_api|pytest|regression
    environment: Mapped[str] = mapped_column(String(32), default="staging")
    status: Mapped[str] = mapped_column(String(24), default="completed")  # running|completed|failed|blocked
    browser: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    viewport: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, default=0)
    blocked_cases: Mapped[int] = mapped_column(Integer, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, default=0.0)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    console_errors: Mapped[list] = mapped_column(JSON, default=list)
    network_failures: Mapped[list] = mapped_column(JSON, default=list)
    screenshots: Mapped[list] = mapped_column(JSON, default=list)
    execution_logs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class QeTestResult(Base):
    __tablename__ = "qe_test_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(ForeignKey("qe_test_runs.id", ondelete="CASCADE"), index=True)
    test_case_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_test_cases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    case_code: Mapped[str] = mapped_column(String(32), default="TC-001")
    scenario: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(24))  # PASS|FAIL|BLOCKED|NOT TESTED
    actual_result: Mapped[str] = mapped_column(Text)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeDefect(Base):
    __tablename__ = "qe_defects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    code: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(240))
    module: Mapped[str] = mapped_column(String(120), default="General")
    environment: Mapped[str] = mapped_column(String(32), default="staging")
    severity: Mapped[str] = mapped_column(String(8), default="P1")  # P0|P1|P2|P3
    priority: Mapped[str] = mapped_column(String(16), default="High")
    status: Mapped[str] = mapped_column(String(32), default="New")  # New|Triaged|Assigned|In Progress|Fixed|Retesting|Verified|Closed|Reopened|False Positive|Duplicate
    browser: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    affected_page: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    steps_to_reproduce: Mapped[list] = mapped_column(JSON, default=list)
    expected_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    actual_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    screenshots: Mapped[list] = mapped_column(JSON, default=list)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    api_response: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trace_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    related_logs: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    assigned_to: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    root_cause_analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    resolution_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class QeDefectComment(Base):
    __tablename__ = "qe_defect_comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    defect_id: Mapped[str] = mapped_column(ForeignKey("qe_defects.id", ondelete="CASCADE"), index=True)
    author: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeFixProposal(Base):
    __tablename__ = "qe_fix_proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    defect_id: Mapped[str] = mapped_column(ForeignKey("qe_defects.id", ondelete="CASCADE"), index=True)
    target_file: Mapped[str] = mapped_column(String(255))
    branch_name: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(Text)
    proposed_patch: Mapped[str] = mapped_column(Text)
    verification_plan: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="pending_approval")  # pending_approval|approved|rejected|verified
    approved_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QePerfRun(Base):
    __tablename__ = "qe_perf_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    test_type: Mapped[str] = mapped_column(String(32), default="load")  # load|stress|spike|endurance|api_perf
    target_url: Mapped[str] = mapped_column(String(512))
    environment: Mapped[str] = mapped_column(String(32), default="staging")
    virtual_users: Mapped[int] = mapped_column(Integer, default=5)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=5)
    total_requests: Mapped[int] = mapped_column(Integer, default=0)
    failed_requests: Mapped[int] = mapped_column(Integer, default=0)
    rps: Mapped[float] = mapped_column(Float, default=0.0)
    avg_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p50_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p95_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p99_ms: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(24), default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeSecurityScan(Base):
    __tablename__ = "qe_security_scans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_url: Mapped[str] = mapped_column(String(512))
    environment: Mapped[str] = mapped_column(String(32), default="staging")
    scan_profile: Mapped[str] = mapped_column(String(48), default="headers_auth_config")
    status: Mapped[str] = mapped_column(String(24), default="completed")
    total_findings: Mapped[int] = mapped_column(Integer, default=0)
    critical_count: Mapped[int] = mapped_column(Integer, default=0)
    high_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeSecurityFinding(Base):
    __tablename__ = "qe_security_findings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scan_id: Mapped[str] = mapped_column(ForeignKey("qe_security_scans.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(64))
    severity: Mapped[str] = mapped_column(String(16))  # critical|high|medium|low|info
    title: Mapped[str] = mapped_column(String(240))
    evidence: Mapped[str] = mapped_column(Text)
    remediation: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="open")  # open|remediated|accepted


class QeRelease(Base):
    __tablename__ = "qe_releases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    version: Mapped[str] = mapped_column(String(64))
    stage: Mapped[str] = mapped_column(String(48), default="Development")
    min_pass_rate: Mapped[float] = mapped_column(Float, default=95.0)
    block_on_p0_p1: Mapped[bool] = mapped_column(Boolean, default=True)
    block_on_critical_sec: Mapped[bool] = mapped_column(Boolean, default=True)
    gate_ready: Mapped[bool] = mapped_column(Boolean, default=False)
    gate_reasons: Mapped[list] = mapped_column(JSON, default=list)
    approved_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    rollback_plan: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QeSloTarget(Base):
    __tablename__ = "qe_slo_targets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    availability_target: Mapped[float] = mapped_column(Float, default=99.5)
    success_rate_target: Mapped[float] = mapped_column(Float, default=98.0)
    p95_latency_target_ms: Mapped[float] = mapped_column(Float, default=1500.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AppRumEvent(Base):
    __tablename__ = "app_rum_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    workspace_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    application_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("qe_applications.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(48), index=True)  # js_error|api_error|web_vital|navigation|asset_error
    page_url: Mapped[str] = mapped_column(String(512))
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lcp_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cls_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    inp_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    load_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    browser: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
