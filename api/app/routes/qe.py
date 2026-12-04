import csv
import io
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.qe import (
    AppRumEvent,
    QeApplication,
    QeDefect,
    QeDefectComment,
    QeFixProposal,
    QePerfRun,
    QeRelease,
    QeSecurityFinding,
    QeSecurityScan,
    QeSloTarget,
    QeTestCase,
    QeTestProject,
    QeTestResult,
    QeTestRun,
    QeTestSuite,
)
from app.models.telemetry import Event
from app.services.qe_engines import (
    analyze_defect_rca,
    auto_create_defect_from_failure,
    collect_infrastructure_metrics,
    evaluate_release_gates,
    execute_automated_api_suite,
    execute_manual_browser_probe,
    execute_performance_test,
    execute_security_scan,
    next_defect_code,
)

router = APIRouter(tags=["Enterprise QE & Monitoring"])


def _ws_filter(q, model, workspace_id: Optional[str]):
    if workspace_id is not None:
        return q.where(model.workspace_id == workspace_id)
    return q


def _check_ws(obj, ctx: TenantContext):
    if not obj or (ctx.workspace_id is not None and obj.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Record not found")


# ---------- Schemas ----------
class ApplicationIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = None
    app_type: str = "web"
    base_url: str = Field(min_length=4, max_length=512)
    environment: str = "staging"
    tech_stack: Optional[str] = None
    owner: Optional[str] = None
    repo_url: Optional[str] = None
    allow_destructive_prod: bool = False


class TestProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    application_id: Optional[str] = None
    description: Optional[str] = None
    plan_summary: Optional[str] = None
    lead_email: Optional[str] = None


class TestSuiteIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    project_id: Optional[str] = None
    application_id: Optional[str] = None
    suite_type: str = "automated_api"
    module: str = "General"
    target_url: Optional[str] = None
    schedule_cron: Optional[str] = None


class TestCaseIn(BaseModel):
    suite_id: str
    code: Optional[str] = None
    module: str = "General"
    scenario: str = Field(min_length=2, max_length=240)
    steps: list[str] = Field(default_factory=list)
    expected_result: str
    priority: str = "P1"
    automation_type: str = "manual"
    request_spec: dict = Field(default_factory=dict)
    assigned_to: Optional[str] = None


class ManualRecordIn(BaseModel):
    status: str  # PASS|FAIL|BLOCKED|NOT TESTED
    actual_result: str
    browser: str = "Chromium"
    viewport: str = "1440x900"
    affected_page: Optional[str] = None
    console_errors: list[str] = Field(default_factory=list)
    create_defect_on_fail: bool = True


class BrowserProbeIn(BaseModel):
    target_url: str
    environment: str = "staging"
    browser: str = "Chromium"
    viewport: str = "1440x900"
    application_id: Optional[str] = None
    suite_id: Optional[str] = None


class DefectIn(BaseModel):
    application_id: Optional[str] = None
    title: str = Field(min_length=3, max_length=240)
    module: str = "General"
    environment: str = "staging"
    severity: str = "P1"
    priority: str = "High"
    browser: Optional[str] = None
    affected_page: Optional[str] = None
    steps_to_reproduce: list[str] = Field(default_factory=list)
    expected_result: Optional[str] = None
    actual_result: Optional[str] = None
    error_message: Optional[str] = None
    api_response: Optional[str] = None
    trace_id: Optional[str] = None
    assigned_to: Optional[str] = None


class DefectUpdateIn(BaseModel):
    status: Optional[str] = None
    severity: Optional[str] = None
    assigned_to: Optional[str] = None
    resolution_details: Optional[str] = None


class CommentIn(BaseModel):
    body: str = Field(min_length=1)


class FixDecisionIn(BaseModel):
    decision: str  # approved|rejected|verified


class PerfRunIn(BaseModel):
    application_id: Optional[str] = None
    test_type: str = "load"
    target_url: str
    environment: str = "staging"
    virtual_users: int = 5
    duration_seconds: int = 3
    authorized_for_prod: bool = False


class SecurityScanIn(BaseModel):
    application_id: Optional[str] = None
    target_url: str
    environment: str = "staging"
    scan_profile: str = "headers_auth_config"
    authorized_for_prod: bool = False


class ReleaseIn(BaseModel):
    application_id: Optional[str] = None
    version: str = Field(min_length=1, max_length=64)
    stage: str = "Staging Verification"
    min_pass_rate: float = 95.0
    block_on_p0_p1: bool = True
    block_on_critical_sec: bool = True
    rollback_plan: Optional[str] = None


class SloTargetIn(BaseModel):
    application_id: Optional[str] = None
    name: str
    availability_target: float = 99.5
    success_rate_target: float = 98.0
    p95_latency_target_ms: float = 1500.0


class RumEventIn(BaseModel):
    application_id: Optional[str] = None
    event_type: str = "web_vital"
    page_url: str
    message: Optional[str] = None
    lcp_ms: Optional[float] = None
    cls_score: Optional[float] = None
    inp_ms: Optional[float] = None
    load_time_ms: Optional[float] = None
    status_code: Optional[int] = None
    browser: Optional[str] = None


# ---------- Application Registry ----------
@router.get("/api/v1/qe/applications")
def list_applications(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeApplication), QeApplication, ctx.workspace_id).order_by(QeApplication.created_at.desc())).all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "description": a.description,
            "app_type": a.app_type,
            "base_url": a.base_url,
            "environment": a.environment,
            "tech_stack": a.tech_stack,
            "owner": a.owner,
            "repo_url": a.repo_url,
            "health_status": a.health_status,
            "allow_destructive_prod": a.allow_destructive_prod,
            "last_checked_at": a.last_checked_at.isoformat() if a.last_checked_at else None,
        }
        for a in rows
    ]


@router.post("/api/v1/qe/applications", status_code=201)
def create_application(payload: ApplicationIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    app = QeApplication(
        workspace_id=ctx.workspace_id,
        name=payload.name,
        description=payload.description,
        app_type=payload.app_type,
        base_url=payload.base_url.rstrip("/"),
        environment=payload.environment,
        tech_stack=payload.tech_stack,
        owner=payload.owner,
        repo_url=payload.repo_url,
        allow_destructive_prod=payload.allow_destructive_prod,
    )
    db.add(app)
    db.commit()
    db.refresh(app)
    return {"id": app.id, "name": app.name, "environment": app.environment, "base_url": app.base_url}


@router.post("/api/v1/qe/applications/{app_id}/health-check")
def check_application_health(app_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    import httpx
    import time

    app = db.get(QeApplication, app_id)
    _check_ws(app, ctx)
    t0 = time.perf_counter()
    status_str = "critical"
    http_code = None
    try:
        with httpx.Client(timeout=8.0, follow_redirects=True, trust_env=False) as client:
            r = client.get(app.base_url)
            http_code = r.status_code
            status_str = "healthy" if r.status_code < 400 else "degraded"
    except Exception:
        status_str = "critical"
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    app.health_status = status_str
    app.last_checked_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": app.id, "health_status": status_str, "http_code": http_code, "latency_ms": latency_ms}


@router.delete("/api/v1/qe/applications/{app_id}")
def delete_application(app_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    app = db.get(QeApplication, app_id)
    _check_ws(app, ctx)
    db.delete(app)
    db.commit()
    return {"deleted": True}


# ---------- Test Projects, Suites & Cases ----------
@router.get("/api/v1/qe/projects")
def list_projects(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeTestProject), QeTestProject, ctx.workspace_id).order_by(QeTestProject.created_at.desc())).all()
    return [{"id": p.id, "name": p.name, "application_id": p.application_id, "description": p.description, "plan_summary": p.plan_summary, "lead_email": p.lead_email} for p in rows]


@router.post("/api/v1/qe/projects", status_code=201)
def create_project(payload: TestProjectIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    proj = QeTestProject(workspace_id=ctx.workspace_id, **payload.model_dump())
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return {"id": proj.id, "name": proj.name}


@router.get("/api/v1/qe/suites")
def list_suites(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeTestSuite), QeTestSuite, ctx.workspace_id).order_by(QeTestSuite.created_at.desc())).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "project_id": s.project_id,
            "application_id": s.application_id,
            "suite_type": s.suite_type,
            "module": s.module,
            "target_url": s.target_url,
            "schedule_cron": s.schedule_cron,
        }
        for s in rows
    ]


@router.post("/api/v1/qe/suites", status_code=201)
def create_suite(payload: TestSuiteIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    suite = QeTestSuite(workspace_id=ctx.workspace_id, **payload.model_dump())
    db.add(suite)
    db.commit()
    db.refresh(suite)
    return {"id": suite.id, "name": suite.name}


@router.get("/api/v1/qe/cases")
def list_cases(suite_id: Optional[str] = None, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    q = _ws_filter(select(QeTestCase), QeTestCase, ctx.workspace_id)
    if suite_id:
        q = q.where(QeTestCase.suite_id == suite_id)
    rows = db.scalars(q.order_by(QeTestCase.created_at.desc())).all()
    return [
        {
            "id": c.id,
            "suite_id": c.suite_id,
            "code": c.code,
            "module": c.module,
            "scenario": c.scenario,
            "steps": c.steps_json,
            "expected_result": c.expected_result,
            "actual_result": c.actual_result,
            "status": c.status,
            "priority": c.priority,
            "automation_type": c.automation_type,
            "request_spec": c.request_spec,
            "assigned_to": c.assigned_to,
            "last_executed_at": c.last_executed_at.isoformat() if c.last_executed_at else None,
        }
        for c in rows
    ]


@router.post("/api/v1/qe/cases", status_code=201)
def create_case(payload: TestCaseIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    cnt = db.scalar(_ws_filter(select(func.count()).select_from(QeTestCase), QeTestCase, ctx.workspace_id)) or 0
    code = payload.code or f"TC-{cnt + 1:03d}"
    tc = QeTestCase(
        workspace_id=ctx.workspace_id,
        suite_id=payload.suite_id,
        code=code,
        module=payload.module,
        scenario=payload.scenario,
        steps_json=payload.steps,
        expected_result=payload.expected_result,
        priority=payload.priority,
        automation_type=payload.automation_type,
        request_spec=payload.request_spec,
        assigned_to=payload.assigned_to,
    )
    db.add(tc)
    db.commit()
    db.refresh(tc)
    return {"id": tc.id, "code": tc.code, "status": tc.status}


@router.post("/api/v1/qe/cases/{case_id}/manual-record")
def record_manual_case(case_id: str, payload: ManualRecordIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    tc = db.get(QeTestCase, case_id)
    _check_ws(tc, ctx)
    tc.status = payload.status
    tc.actual_result = payload.actual_result
    tc.last_executed_at = datetime.now(timezone.utc)

    run = QeTestRun(
        workspace_id=ctx.workspace_id,
        suite_id=tc.suite_id,
        run_type="manual_qa",
        environment="staging",
        status="completed" if payload.status == "PASS" else ("blocked" if payload.status == "BLOCKED" else "failed"),
        browser=payload.browser,
        viewport=payload.viewport,
        total_cases=1,
        passed_cases=1 if payload.status == "PASS" else 0,
        failed_cases=1 if payload.status == "FAIL" else 0,
        blocked_cases=1 if payload.status == "BLOCKED" else 0,
        pass_rate=100.0 if payload.status == "PASS" else 0.0,
        console_errors=payload.console_errors,
        triggered_by=ctx.user.email if ctx.user else "manual-qa",
        finished_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()
    db.add(
        QeTestResult(
            run_id=run.id,
            test_case_id=tc.id,
            case_code=tc.code,
            scenario=tc.scenario,
            status=payload.status,
            actual_result=payload.actual_result,
            evidence_json={"browser": payload.browser, "viewport": payload.viewport},
        )
    )

    defect_code = None
    if payload.status == "FAIL" and payload.create_defect_on_fail:
        d = auto_create_defect_from_failure(
            db,
            workspace_id=ctx.workspace_id,
            application_id=None,
            title=f"[{tc.code}] Manual QA failure: {tc.scenario}",
            module=tc.module,
            environment="staging",
            severity="P1",
            browser=payload.browser,
            affected_page=payload.affected_page,
            steps=tc.steps_json,
            expected_result=tc.expected_result,
            actual_result=payload.actual_result,
            error_message="; ".join(payload.console_errors) if payload.console_errors else None,
        )
        defect_code = d.code
    db.commit()
    return {"case_id": tc.id, "run_id": run.id, "status": tc.status, "defect_code": defect_code}


@router.post("/api/v1/qe/suites/{suite_id}/execute")
def execute_suite(suite_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    suite = db.get(QeTestSuite, suite_id)
    _check_ws(suite, ctx)
    cases = db.scalars(select(QeTestCase).where(QeTestCase.suite_id == suite.id)).all()
    if not cases:
        raise HTTPException(status_code=400, detail="Suite has no test cases to execute")
    app = db.get(QeApplication, suite.application_id) if suite.application_id else None
    target_url = suite.target_url or (app.base_url if app else "")
    env = app.environment if app else "staging"
    run = execute_automated_api_suite(
        db,
        suite=suite,
        cases=cases,
        base_url=target_url,
        environment=env,
        triggered_by=ctx.user.email if ctx.user else "qe-runner",
        workspace_id=ctx.workspace_id,
    )
    return {
        "run_id": run.id,
        "status": run.status,
        "total_cases": run.total_cases,
        "passed_cases": run.passed_cases,
        "failed_cases": run.failed_cases,
        "blocked_cases": run.blocked_cases,
        "pass_rate": run.pass_rate,
        "duration_ms": run.duration_ms,
        "execution_logs": run.execution_logs,
    }


@router.post("/api/v1/qe/browser/probe")
def run_browser_probe(payload: BrowserProbeIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    run = execute_manual_browser_probe(
        db,
        target_url=payload.target_url,
        environment=payload.environment,
        browser=payload.browser,
        viewport=payload.viewport,
        application_id=payload.application_id,
        suite_id=payload.suite_id,
        triggered_by=ctx.user.email if ctx.user else "manual-tester",
        workspace_id=ctx.workspace_id,
    )
    return {
        "run_id": run.id,
        "status": run.status,
        "browser": run.browser,
        "viewport": run.viewport,
        "console_errors": run.console_errors,
        "network_failures": run.network_failures,
        "execution_logs": run.execution_logs,
    }


@router.get("/api/v1/qe/runs")
def list_test_runs(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeTestRun), QeTestRun, ctx.workspace_id).order_by(QeTestRun.started_at.desc()).limit(50)).all()
    return [
        {
            "id": r.id,
            "suite_id": r.suite_id,
            "run_type": r.run_type,
            "environment": r.environment,
            "status": r.status,
            "browser": r.browser,
            "total_cases": r.total_cases,
            "passed_cases": r.passed_cases,
            "failed_cases": r.failed_cases,
            "blocked_cases": r.blocked_cases,
            "pass_rate": r.pass_rate,
            "duration_ms": r.duration_ms,
            "execution_logs": r.execution_logs,
            "started_at": r.started_at.isoformat(),
        }
        for r in rows
    ]


# ---------- Defects, RCA & Approval-Based Fixes ----------
@router.get("/api/v1/qe/defects")
def list_defects(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeDefect), QeDefect, ctx.workspace_id).order_by(QeDefect.detected_at.desc())).all()
    return [
        {
            "id": d.id,
            "code": d.code,
            "title": d.title,
            "module": d.module,
            "environment": d.environment,
            "severity": d.severity,
            "priority": d.priority,
            "status": d.status,
            "affected_page": d.affected_page,
            "error_message": d.error_message,
            "assigned_to": d.assigned_to,
            "root_cause_analysis": d.root_cause_analysis,
            "resolution_details": d.resolution_details,
            "detected_at": d.detected_at.isoformat(),
            "resolved_at": d.resolved_at.isoformat() if d.resolved_at else None,
        }
        for d in rows
    ]


@router.post("/api/v1/qe/defects", status_code=201)
def create_defect(payload: DefectIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    d = QeDefect(
        workspace_id=ctx.workspace_id,
        code=next_defect_code(db, ctx.workspace_id),
        **payload.model_dump(),
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return {"id": d.id, "code": d.code, "status": d.status}


@router.patch("/api/v1/qe/defects/{defect_id}")
def update_defect(defect_id: str, payload: DefectUpdateIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    d = db.get(QeDefect, defect_id)
    _check_ws(d, ctx)
    if payload.status:
        d.status = payload.status
        if payload.status in ("Fixed", "Verified", "Closed"):
            d.resolved_at = datetime.now(timezone.utc)
        elif payload.status == "Reopened":
            d.resolved_at = None
    if payload.severity:
        d.severity = payload.severity
    if payload.assigned_to is not None:
        d.assigned_to = payload.assigned_to
    if payload.resolution_details is not None:
        d.resolution_details = payload.resolution_details
    db.commit()
    return {"id": d.id, "code": d.code, "status": d.status}


@router.post("/api/v1/qe/defects/{defect_id}/comments", status_code=201)
def add_defect_comment(defect_id: str, payload: CommentIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    d = db.get(QeDefect, defect_id)
    _check_ws(d, ctx)
    c = QeDefectComment(defect_id=d.id, author=ctx.user.email if ctx.user else "engineer", body=payload.body)
    db.add(c)
    db.commit()
    return {"id": c.id, "author": c.author, "body": c.body}


@router.post("/api/v1/qe/defects/{defect_id}/analyze-rca")
def run_defect_rca(defect_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    d = db.get(QeDefect, defect_id)
    _check_ws(d, ctx)
    rca = analyze_defect_rca(db, d)
    return rca


@router.post("/api/v1/qe/defects/{defect_id}/fix-proposal", status_code=201)
def propose_fix(defect_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    d = db.get(QeDefect, defect_id)
    _check_ws(d, ctx)
    rca = d.root_cause_analysis or analyze_defect_rca(db, d)
    proposal = QeFixProposal(
        workspace_id=ctx.workspace_id,
        defect_id=d.id,
        target_file=f"app/modules/{d.module.lower().replace(' ', '_')}.py",
        branch_name=f"fix/{d.code.lower()}",
        summary=rca.get("recommended_fix", "Apply defensive validation and regression test."),
        proposed_patch=(
            f"# Approval-gated patch proposal for {d.code}\n"
            f"# Branch: fix/{d.code.lower()}\n"
            f"# Confirmed error: {d.error_message or d.actual_result or 'See defect evidence'}\n"
            "# Action: Add explicit validation + error handling + regression test.\n"
        ),
        verification_plan=rca.get("verification_steps", ["Run pytest", "Retest failing case"]),
        status="pending_approval",
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return {
        "id": proposal.id,
        "branch_name": proposal.branch_name,
        "status": proposal.status,
        "summary": proposal.summary,
        "proposed_patch": proposal.proposed_patch,
    }


@router.get("/api/v1/qe/fix-proposals")
def list_fix_proposals(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeFixProposal), QeFixProposal, ctx.workspace_id).order_by(QeFixProposal.created_at.desc())).all()
    return [
        {
            "id": p.id,
            "defect_id": p.defect_id,
            "target_file": p.target_file,
            "branch_name": p.branch_name,
            "summary": p.summary,
            "proposed_patch": p.proposed_patch,
            "status": p.status,
            "approved_by": p.approved_by,
        }
        for p in rows
    ]


@router.post("/api/v1/qe/fix-proposals/{proposal_id}/decision")
def decide_fix_proposal(proposal_id: str, payload: FixDecisionIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    p = db.get(QeFixProposal, proposal_id)
    _check_ws(p, ctx)
    if payload.decision not in ("approved", "rejected", "verified"):
        raise HTTPException(status_code=400, detail="Invalid decision")
    p.status = payload.decision
    p.approved_by = ctx.user.email if ctx.user else "developer"
    p.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": p.id, "status": p.status, "approved_by": p.approved_by}


# ---------- Performance, Security & Releases ----------
@router.get("/api/v1/qe/performance")
def list_perf_runs(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QePerfRun), QePerfRun, ctx.workspace_id).order_by(QePerfRun.created_at.desc()).limit(30)).all()
    return [
        {
            "id": r.id,
            "test_type": r.test_type,
            "target_url": r.target_url,
            "environment": r.environment,
            "virtual_users": r.virtual_users,
            "duration_seconds": r.duration_seconds,
            "total_requests": r.total_requests,
            "failed_requests": r.failed_requests,
            "rps": r.rps,
            "avg_ms": r.avg_ms,
            "p50_ms": r.p50_ms,
            "p95_ms": r.p95_ms,
            "p99_ms": r.p99_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/api/v1/qe/performance/run", status_code=201)
def run_perf_test(payload: PerfRunIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    if payload.environment == "production" and not payload.authorized_for_prod:
        raise HTTPException(status_code=403, detail="Production load/stress tests require explicit authorization")
    r = execute_performance_test(
        db,
        target_url=payload.target_url,
        test_type=payload.test_type,
        environment=payload.environment,
        virtual_users=payload.virtual_users,
        duration_seconds=payload.duration_seconds,
        application_id=payload.application_id,
        workspace_id=ctx.workspace_id,
    )
    return {
        "id": r.id,
        "total_requests": r.total_requests,
        "failed_requests": r.failed_requests,
        "rps": r.rps,
        "avg_ms": r.avg_ms,
        "p95_ms": r.p95_ms,
        "p99_ms": r.p99_ms,
    }


@router.get("/api/v1/qe/security")
def list_security_scans(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    scans = db.scalars(_ws_filter(select(QeSecurityScan), QeSecurityScan, ctx.workspace_id).order_by(QeSecurityScan.created_at.desc()).limit(20)).all()
    out = []
    for s in scans:
        findings = db.scalars(select(QeSecurityFinding).where(QeSecurityFinding.scan_id == s.id)).all()
        out.append(
            {
                "id": s.id,
                "target_url": s.target_url,
                "environment": s.environment,
                "scan_profile": s.scan_profile,
                "total_findings": s.total_findings,
                "critical_count": s.critical_count,
                "high_count": s.high_count,
                "created_at": s.created_at.isoformat(),
                "findings": [
                    {
                        "id": f.id,
                        "category": f.category,
                        "severity": f.severity,
                        "title": f.title,
                        "evidence": f.evidence,
                        "remediation": f.remediation,
                        "status": f.status,
                    }
                    for f in findings
                ],
            }
        )
    return out


@router.post("/api/v1/qe/security/scan", status_code=201)
def run_sec_scan(payload: SecurityScanIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    if payload.environment == "production" and not payload.authorized_for_prod:
        raise HTTPException(status_code=403, detail="Production security scans require explicit authorization")
    scan, findings = execute_security_scan(
        db,
        target_url=payload.target_url,
        environment=payload.environment,
        scan_profile=payload.scan_profile,
        application_id=payload.application_id,
        workspace_id=ctx.workspace_id,
    )
    return {
        "id": scan.id,
        "total_findings": scan.total_findings,
        "critical_count": scan.critical_count,
        "high_count": scan.high_count,
        "findings": [{"title": f.title, "severity": f.severity, "category": f.category} for f in findings],
    }


@router.get("/api/v1/qe/releases")
def list_releases(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeRelease), QeRelease, ctx.workspace_id).order_by(QeRelease.created_at.desc())).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "stage": r.stage,
            "min_pass_rate": r.min_pass_rate,
            "gate_ready": r.gate_ready,
            "gate_reasons": r.gate_reasons,
            "approved_by": r.approved_by,
            "rollback_plan": r.rollback_plan,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/api/v1/qe/releases", status_code=201)
def create_release(payload: ReleaseIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    rel = QeRelease(workspace_id=ctx.workspace_id, **payload.model_dump())
    db.add(rel)
    db.commit()
    rel = evaluate_release_gates(db, rel)
    return {"id": rel.id, "version": rel.version, "gate_ready": rel.gate_ready, "gate_reasons": rel.gate_reasons}


@router.post("/api/v1/qe/releases/{release_id}/evaluate")
def reevaluate_release(release_id: str, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rel = db.get(QeRelease, release_id)
    _check_ws(rel, ctx)
    rel = evaluate_release_gates(db, rel)
    return {"id": rel.id, "gate_ready": rel.gate_ready, "gate_reasons": rel.gate_reasons}


@router.get("/api/v1/qe/reports/summary")
def qe_report_summary(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    cases = db.scalars(_ws_filter(select(QeTestCase), QeTestCase, ctx.workspace_id)).all()
    defects = db.scalars(_ws_filter(select(QeDefect), QeDefect, ctx.workspace_id)).all()
    perf = db.scalars(_ws_filter(select(QePerfRun), QePerfRun, ctx.workspace_id).order_by(QePerfRun.created_at.desc()).limit(1)).first()

    total_c = len(cases)
    passed_c = sum(1 for c in cases if c.status == "PASS")
    failed_c = sum(1 for c in cases if c.status == "FAIL")
    blocked_c = sum(1 for c in cases if c.status == "BLOCKED")
    open_d = sum(1 for d in defects if d.status not in ("Fixed", "Verified", "Closed", "False Positive", "Duplicate"))

    return {
        "test_execution": {
            "total_cases": total_c,
            "passed": passed_c,
            "failed": failed_c,
            "blocked": blocked_c,
            "not_tested": total_c - passed_c - failed_c - blocked_c,
            "pass_percentage": round((passed_c / total_c) * 100.0, 2) if total_c else 0.0,
        },
        "defects": {
            "total": len(defects),
            "open": open_d,
            "critical_p0": sum(1 for d in defects if d.severity == "P0"),
            "high_p1": sum(1 for d in defects if d.severity == "P1"),
            "fixed": sum(1 for d in defects if d.status in ("Fixed", "Verified", "Closed")),
            "reopened": sum(1 for d in defects if d.status == "Reopened"),
        },
        "latest_performance": {
            "rps": perf.rps if perf else 0.0,
            "p95_ms": perf.p95_ms if perf else 0.0,
            "p99_ms": perf.p99_ms if perf else 0.0,
        },
    }


@router.get("/api/v1/qe/reports/export.csv")
def export_qe_csv(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    defects = db.scalars(_ws_filter(select(QeDefect), QeDefect, ctx.workspace_id)).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Code", "Title", "Module", "Environment", "Severity", "Status", "Detected At"])
    for d in defects:
        writer.writerow([d.code, d.title, d.module, d.environment, d.severity, d.status, d.detected_at.isoformat()])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv")


# ---------- Application Monitoring (RUM, Backend, Infra, SLOs) ----------
@router.post("/api/v1/monitoring/rum", status_code=201)
def ingest_rum_event(payload: RumEventIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    ev = AppRumEvent(workspace_id=ctx.workspace_id, **payload.model_dump())
    db.add(ev)
    db.commit()
    return {"id": ev.id, "recorded": True}


@router.get("/api/v1/monitoring/frontend")
def get_frontend_monitoring(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(AppRumEvent), AppRumEvent, ctx.workspace_id).order_by(AppRumEvent.created_at.desc()).limit(100)).all()
    js_errors = sum(1 for r in rows if r.event_type == "js_error")
    api_errors = sum(1 for r in rows if r.event_type == "api_error")
    lcps = [r.lcp_ms for r in rows if r.lcp_ms is not None]
    loads = [r.load_time_ms for r in rows if r.load_time_ms is not None]
    return {
        "total_events": len(rows),
        "js_errors": js_errors,
        "api_errors": api_errors,
        "avg_lcp_ms": round(sum(lcps) / len(lcps), 2) if lcps else None,
        "avg_load_ms": round(sum(loads) / len(loads), 2) if loads else None,
        "recent": [
            {
                "id": r.id,
                "event_type": r.event_type,
                "page_url": r.page_url,
                "message": r.message,
                "lcp_ms": r.lcp_ms,
                "load_time_ms": r.load_time_ms,
                "status_code": r.status_code,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[:25]
        ],
    }


@router.get("/api/v1/monitoring/backend")
def get_backend_monitoring(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    events = db.scalars(_ws_filter(select(Event), Event, ctx.workspace_id).order_by(Event.timestamp.desc()).limit(500)).all()
    total = len(events)
    errors = sum(1 for e in events if e.status == "error")
    lats = sorted(e.latency_ms for e in events)
    p95 = lats[min(len(lats) - 1, int(0.95 * len(lats)))] if lats else 0.0
    return {
        "total_requests": total,
        "error_count": errors,
        "error_rate_pct": round((errors / total) * 100.0, 2) if total else 0.0,
        "avg_latency_ms": round(sum(lats) / total, 2) if total else 0.0,
        "p95_latency_ms": round(p95, 2),
    }


@router.get("/api/v1/monitoring/infrastructure")
def get_infra_monitoring():
    return collect_infrastructure_metrics()


@router.get("/api/v1/monitoring/slos")
def list_slos(ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    rows = db.scalars(_ws_filter(select(QeSloTarget), QeSloTarget, ctx.workspace_id)).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "availability_target": s.availability_target,
            "success_rate_target": s.success_rate_target,
            "p95_latency_target_ms": s.p95_latency_target_ms,
        }
        for s in rows
    ]


@router.post("/api/v1/monitoring/slos", status_code=201)
def create_slo(payload: SloTargetIn, ctx: TenantContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    slo = QeSloTarget(workspace_id=ctx.workspace_id, **payload.model_dump())
    db.add(slo)
    db.commit()
    db.refresh(slo)
    return {"id": slo.id, "name": slo.name}
