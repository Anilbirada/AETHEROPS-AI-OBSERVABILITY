import math
import os
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from typing import Optional
import httpx
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import engine
from app.models.qe import (
    AppRumEvent,
    QeApplication,
    QeDefect,
    QeFixProposal,
    QePerfRun,
    QeRelease,
    QeSecurityFinding,
    QeSecurityScan,
    QeSloTarget,
    QeTestCase,
    QeTestResult,
    QeTestRun,
    QeTestSuite,
)
from app.models.telemetry import Event


SECRET_PATTERNS = [
    ("OpenAI Key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub Token", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("Google API Key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def next_defect_code(db: Session, workspace_id: Optional[str]) -> str:
    q = select(func.count()).select_from(QeDefect)
    if workspace_id is not None:
        q = q.where(QeDefect.workspace_id == workspace_id)
    n = (db.scalar(q) or 0) + 1
    return f"BUG-{n:03d}"


def auto_create_defect_from_failure(
    db: Session,
    *,
    workspace_id: Optional[str],
    application_id: Optional[str],
    title: str,
    module: str,
    environment: str,
    severity: str = "P1",
    browser: Optional[str] = None,
    affected_page: Optional[str] = None,
    steps: Optional[list] = None,
    expected_result: Optional[str] = None,
    actual_result: Optional[str] = None,
    error_message: Optional[str] = None,
    api_response: Optional[str] = None,
    trace_id: Optional[str] = None,
) -> QeDefect:
    defect = QeDefect(
        workspace_id=workspace_id,
        application_id=application_id,
        code=next_defect_code(db, workspace_id),
        title=title[:240],
        module=module[:120],
        environment=environment,
        severity=severity,
        priority="Critical" if severity == "P0" else ("High" if severity == "P1" else "Medium"),
        status="New",
        browser=browser,
        affected_page=affected_page,
        steps_to_reproduce=steps or [],
        expected_result=expected_result,
        actual_result=actual_result,
        error_message=error_message,
        api_response=api_response,
        trace_id=trace_id,
    )
    db.add(defect)
    db.flush()
    return defect


def execute_automated_api_suite(
    db: Session,
    *,
    suite: QeTestSuite,
    cases: list[QeTestCase],
    base_url: str,
    environment: str,
    triggered_by: Optional[str],
    workspace_id: Optional[str],
) -> QeTestRun:
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    target_base = (base_url or suite.target_url or "").rstrip("/")

    run = QeTestRun(
        workspace_id=workspace_id,
        suite_id=suite.id,
        application_id=suite.application_id,
        run_type="automated_api",
        environment=environment,
        status="running",
        total_cases=len(cases),
        triggered_by=triggered_by,
        started_at=started,
    )
    db.add(run)
    db.flush()

    passed = 0
    failed = 0
    blocked = 0
    logs: list[str] = []
    network_failures: list[dict] = []

    if not target_base:
        for tc in cases:
            blocked += 1
            tc.status = "BLOCKED"
            tc.actual_result = "Target URL is not configured for automated execution."
            tc.last_executed_at = datetime.now(timezone.utc)
            db.add(
                QeTestResult(
                    run_id=run.id,
                    test_case_id=tc.id,
                    case_code=tc.code,
                    scenario=tc.scenario,
                    status="BLOCKED",
                    actual_result=tc.actual_result,
                    duration_ms=0.0,
                )
            )
        run.status = "blocked"
        run.blocked_cases = blocked
        run.execution_logs = "BLOCKED: No target_url configured on suite or application."
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
        return run

    with httpx.Client(timeout=10.0, follow_redirects=True, trust_env=False) as client:
        for tc in cases:
            spec = tc.request_spec or {}
            method = str(spec.get("method", "GET")).upper()
            path = str(spec.get("path", "/health"))
            if not path.startswith("http"):
                url = f"{target_base}/{path.lstrip('/')}" if path != "/" else target_base + "/"
            else:
                url = path
            expected_status = int(spec.get("expected_status", 200))
            expected_contains = spec.get("expected_contains")
            body_json = spec.get("body")

            c_start = time.perf_counter()
            try:
                resp = client.request(method, url, json=body_json if body_json is not None else None)
                c_ms = round((time.perf_counter() - c_start) * 1000.0, 2)
                body_preview = (resp.text or "")[:500]
                ok = resp.status_code == expected_status
                if ok and expected_contains:
                    ok = str(expected_contains) in resp.text

                if ok:
                    passed += 1
                    tc.status = "PASS"
                    tc.actual_result = f"HTTP {resp.status_code} in {c_ms} ms"
                    logs.append(f"[PASS] {tc.code} {method} {url} -> {resp.status_code} ({c_ms} ms)")
                else:
                    failed += 1
                    tc.status = "FAIL"
                    tc.actual_result = f"Expected HTTP {expected_status}, got {resp.status_code} ({c_ms} ms)"
                    logs.append(f"[FAIL] {tc.code} {method} {url} -> {resp.status_code} ({c_ms} ms)")
                    network_failures.append({"url": url, "status": resp.status_code, "case": tc.code})
                    auto_create_defect_from_failure(
                        db,
                        workspace_id=workspace_id,
                        application_id=suite.application_id,
                        title=f"[{tc.code}] {tc.scenario} failed (HTTP {resp.status_code})",
                        module=tc.module,
                        environment=environment,
                        severity="P1" if resp.status_code >= 500 else "P2",
                        affected_page=url,
                        steps=tc.steps_json,
                        expected_result=tc.expected_result,
                        actual_result=tc.actual_result,
                        error_message=f"HTTP {resp.status_code} != {expected_status}",
                        api_response=body_preview,
                    )
            except Exception as exc:
                c_ms = round((time.perf_counter() - c_start) * 1000.0, 2)
                failed += 1
                tc.status = "FAIL"
                tc.actual_result = f"Request error: {exc}"
                logs.append(f"[FAIL] {tc.code} {method} {url} -> {exc}")
                network_failures.append({"url": url, "error": str(exc), "case": tc.code})
                auto_create_defect_from_failure(
                    db,
                    workspace_id=workspace_id,
                    application_id=suite.application_id,
                    title=f"[{tc.code}] Connection/request failure on {url}",
                    module=tc.module,
                    environment=environment,
                    severity="P0",
                    affected_page=url,
                    steps=tc.steps_json,
                    expected_result=tc.expected_result,
                    actual_result=tc.actual_result,
                    error_message=str(exc),
                )

            tc.last_executed_at = datetime.now(timezone.utc)
            db.add(
                QeTestResult(
                    run_id=run.id,
                    test_case_id=tc.id,
                    case_code=tc.code,
                    scenario=tc.scenario,
                    status=tc.status,
                    actual_result=tc.actual_result or "",
                    duration_ms=c_ms,
                    evidence_json={"url": url, "method": method},
                )
            )

    total = len(cases)
    run.passed_cases = passed
    run.failed_cases = failed
    run.blocked_cases = blocked
    run.pass_rate = round((passed / total) * 100.0, 2) if total else 0.0
    run.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    run.status = "completed" if failed == 0 and blocked == 0 else "failed"
    run.network_failures = network_failures
    run.execution_logs = "\n".join(logs)
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run


def execute_manual_browser_probe(
    db: Session,
    *,
    target_url: str,
    environment: str,
    browser: str,
    viewport: str,
    application_id: Optional[str],
    suite_id: Optional[str],
    triggered_by: Optional[str],
    workspace_id: Optional[str],
) -> QeTestRun:
    """Run real Playwright browser verification if installed; otherwise return honest BLOCKED status."""
    started = datetime.now(timezone.utc)
    try:
        from playwright.sync_api import sync_playwright  # type: ignore
    except ImportError:
        run = QeTestRun(
            workspace_id=workspace_id,
            suite_id=suite_id,
            application_id=application_id,
            run_type="manual_browser",
            environment=environment,
            status="blocked",
            browser=browser,
            viewport=viewport,
            blocked_cases=1,
            total_cases=1,
            execution_logs="BLOCKED: Playwright is not installed on this server runtime. Use interactive step recording or install playwright + chromium.",
            triggered_by=triggered_by,
            started_at=started,
            finished_at=datetime.now(timezone.utc),
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run

    t0 = time.perf_counter()
    console_errors: list[str] = []
    network_failures: list[dict] = []
    title = ""
    status = "completed"
    logs: list[str] = []

    try:
        w, h = (int(x) for x in viewport.lower().split("x"))
    except Exception:
        w, h = 1440, 900

    try:
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            ctx = b.new_context(viewport={"width": w, "height": h})
            page = ctx.new_page()
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("response", lambda r: network_failures.append({"url": r.url, "status": r.status}) if r.status >= 400 else None)
            resp = page.goto(target_url, wait_until="domcontentloaded", timeout=15000)
            title = page.title()
            logs.append(f"Navigated to {target_url} (HTTP {resp.status if resp else 'n/a'}), title='{title}'")
            b.close()
    except Exception as exc:
        status = "failed"
        logs.append(f"Browser error: {exc}")

    run = QeTestRun(
        workspace_id=workspace_id,
        suite_id=suite_id,
        application_id=application_id,
        run_type="manual_browser",
        environment=environment,
        status=status if not console_errors and not network_failures else "failed",
        browser=browser,
        viewport=viewport,
        total_cases=1,
        passed_cases=1 if status == "completed" and not console_errors and not network_failures else 0,
        failed_cases=0 if status == "completed" and not console_errors and not network_failures else 1,
        pass_rate=100.0 if status == "completed" and not console_errors and not network_failures else 0.0,
        duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        console_errors=console_errors,
        network_failures=network_failures,
        execution_logs="\n".join(logs),
        triggered_by=triggered_by,
        started_at=started,
        finished_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def execute_performance_test(
    db: Session,
    *,
    target_url: str,
    test_type: str,
    environment: str,
    virtual_users: int,
    duration_seconds: int,
    application_id: Optional[str],
    workspace_id: Optional[str],
) -> QePerfRun:
    import concurrent.futures

    vus = max(1, min(virtual_users, 25))
    dur = max(1, min(duration_seconds, 15))
    latencies: list[float] = []
    failed = 0
    total = 0
    deadline = time.perf_counter() + dur
    t0 = time.perf_counter()

    def _worker() -> tuple[list[float], int]:
        local_lats: list[float] = []
        local_fail = 0
        with httpx.Client(timeout=5.0, follow_redirects=True, trust_env=False) as client:
            while not local_lats or time.perf_counter() < deadline:
                s_t = time.perf_counter()
                try:
                    r = client.get(target_url)
                    local_lats.append((time.perf_counter() - s_t) * 1000.0)
                    if r.status_code >= 400:
                        local_fail += 1
                except Exception:
                    local_lats.append((time.perf_counter() - s_t) * 1000.0)
                    local_fail += 1
        return local_lats, local_fail

    with concurrent.futures.ThreadPoolExecutor(max_workers=vus) as pool:
        for lats, f_cnt in pool.map(lambda _: _worker(), range(vus)):
            latencies.extend(lats)
            failed += f_cnt
            total += len(lats)

    elapsed = max(0.001, time.perf_counter() - t0)
    latencies.sort()
    avg_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0

    perf = QePerfRun(
        workspace_id=workspace_id,
        application_id=application_id,
        test_type=test_type,
        target_url=target_url,
        environment=environment,
        virtual_users=vus,
        duration_seconds=dur,
        total_requests=total,
        failed_requests=failed,
        rps=round(total / elapsed, 2),
        avg_ms=avg_ms,
        p50_ms=_percentile(latencies, 50),
        p95_ms=_percentile(latencies, 95),
        p99_ms=_percentile(latencies, 99),
        status="completed",
    )
    db.add(perf)
    db.commit()
    db.refresh(perf)
    return perf


def execute_security_scan(
    db: Session,
    *,
    target_url: str,
    environment: str,
    scan_profile: str,
    application_id: Optional[str],
    workspace_id: Optional[str],
) -> tuple[QeSecurityScan, list[QeSecurityFinding]]:
    scan = QeSecurityScan(
        workspace_id=workspace_id,
        application_id=application_id,
        target_url=target_url,
        environment=environment,
        scan_profile=scan_profile,
        status="completed",
    )
    db.add(scan)
    db.flush()

    findings: list[QeSecurityFinding] = []
    if not target_url.lower().startswith("https://") and "localhost" not in target_url and "127.0.0.1" not in target_url:
        findings.append(
            QeSecurityFinding(
                scan_id=scan.id,
                category="TLS Configuration",
                severity="high",
                title="Target endpoint does not enforce HTTPS",
                evidence=f"Target URL uses cleartext HTTP: {target_url}",
                remediation="Enforce HTTPS/TLS 1.2+ and redirect HTTP traffic to HTTPS.",
            )
        )

    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, trust_env=False) as client:
            resp = client.get(target_url)
            headers = {k.lower(): v for k, v in resp.headers.items()}

            required_headers = [
                ("content-security-policy", "medium", "Missing Content-Security-Policy (CSP) header", "Add a strict Content-Security-Policy header to mitigate XSS."),
                ("x-content-type-options", "low", "Missing X-Content-Type-Options header", "Set X-Content-Type-Options: nosniff."),
                ("x-frame-options", "medium", "Missing X-Frame-Options header", "Set X-Frame-Options: DENY or SAMEORIGIN to prevent clickjacking."),
            ]
            for h_name, sev, title, rem in required_headers:
                if h_name not in headers:
                    findings.append(
                        QeSecurityFinding(
                            scan_id=scan.id,
                            category="Security Headers",
                            severity=sev,
                            title=title,
                            evidence=f"Header '{h_name}' absent in response from {target_url}",
                            remediation=rem,
                        )
                    )

            if headers.get("access-control-allow-origin") == "*":
                findings.append(
                    QeSecurityFinding(
                        scan_id=scan.id,
                        category="CORS Misconfiguration",
                        severity="medium",
                        title="Wildcard CORS policy detected",
                        evidence="Access-Control-Allow-Origin: *",
                        remediation="Restrict CORS_ORIGINS to explicit trusted frontend origins.",
                    )
                )

            body_text = resp.text[:50000]
            for label, pat in SECRET_PATTERNS:
                if pat.search(body_text):
                    findings.append(
                        QeSecurityFinding(
                            scan_id=scan.id,
                            category="Exposed Secrets",
                            severity="critical",
                            title=f"Potential {label} exposed in HTTP response",
                            evidence=f"Pattern {label} matched in response body from {target_url}",
                            remediation="Revoke the exposed credential immediately and remove it from public responses.",
                        )
                    )
    except Exception as exc:
        findings.append(
            QeSecurityFinding(
                scan_id=scan.id,
                category="Reachability",
                severity="info",
                title="Target URL unreachable during security scan",
                evidence=str(exc),
                remediation="Verify network connectivity and target URL availability.",
            )
        )

    for f in findings:
        db.add(f)

    scan.total_findings = len(findings)
    scan.critical_count = sum(1 for f in findings if f.severity == "critical")
    scan.high_count = sum(1 for f in findings if f.severity == "high")
    db.commit()
    db.refresh(scan)
    return scan, findings


def analyze_defect_rca(db: Session, defect: QeDefect) -> dict:
    """Generate structured RCA strictly distinguishing confirmed facts from AI/diagnostic hypotheses."""
    confirmed_facts = [
        f"Defect {defect.code}: {defect.title} (Severity {defect.severity}, Status {defect.status})",
        f"Module: {defect.module} | Environment: {defect.environment}",
    ]
    if defect.affected_page:
        confirmed_facts.append(f"Affected endpoint/page: {defect.affected_page}")
    if defect.error_message:
        confirmed_facts.append(f"Observed error: {defect.error_message}")
    if defect.trace_id:
        confirmed_facts.append(f"Linked trace_id: {defect.trace_id}")

    settings = get_settings()
    ai_source = "local-diagnostics"
    hypothesis = (
        "Likely cause: unhandled validation, upstream timeout, or contract mismatch in the target endpoint/handler."
    )
    recommended_fix = "Add defensive input/status validation, structured error handling, and regression test coverage."

    if settings.ai_base_url and settings.ai_api_key:
        try:
            prompt = (
                "Analyze this software defect. Separate confirmed facts from hypotheses.\n"
                f"Facts: {confirmed_facts}\nActual: {defect.actual_result}\nAPI Response: {defect.api_response}\n"
            )
            with httpx.Client(timeout=15.0) as client:
                r = client.post(
                    f"{settings.ai_base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                    json={
                        "model": settings.ai_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                )
                if r.status_code == 200:
                    content = r.json()["choices"][0]["message"]["content"]
                    hypothesis = content[:1200]
                    ai_source = settings.ai_model
        except Exception:
            pass

    rca = {
        "source": ai_source,
        "confirmed_facts": confirmed_facts,
        "problem_summary": defect.title,
        "suspected_root_cause_hypothesis": hypothesis,
        "relevant_source_files": [f"module:{defect.module}"],
        "affected_components": [defect.module, defect.environment],
        "recommended_fix": recommended_fix,
        "regression_risks": ["Verify dependent API consumers and auth/tenant isolation remain intact."],
        "verification_steps": [
            "Create branch fix and apply patch after developer approval.",
            "Run Pytest unit/integration suite and Vite build.",
            "Re-execute failing test case and verify status transitions to Verified.",
        ],
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }
    defect.root_cause_analysis = rca
    db.commit()
    return rca


def evaluate_release_gates(db: Session, release: QeRelease) -> QeRelease:
    reasons: list[str] = []
    ready = True

    latest_run_q = (
        select(QeTestRun)
        .where(QeTestRun.status != "blocked")
        .order_by(QeTestRun.started_at.desc())
        .limit(1)
    )
    if release.workspace_id is not None:
        latest_run_q = latest_run_q.where(QeTestRun.workspace_id == release.workspace_id)
    if release.application_id is not None:
        latest_run_q = latest_run_q.where(QeTestRun.application_id == release.application_id)
    latest_run = db.scalar(latest_run_q)

    if not latest_run:
        ready = False
        reasons.append("No test run recorded for this release scope.")
    elif latest_run.pass_rate < release.min_pass_rate:
        ready = False
        reasons.append(f"Latest test pass rate {latest_run.pass_rate}% is below gate {release.min_pass_rate}%.")

    if release.block_on_p0_p1:
        def_q = select(func.count()).select_from(QeDefect).where(
            QeDefect.severity.in_(["P0", "P1"]),
            QeDefect.status.notin_(["Fixed", "Verified", "Closed", "False Positive", "Duplicate"]),
        )
        if release.workspace_id is not None:
            def_q = def_q.where(QeDefect.workspace_id == release.workspace_id)
        open_crit = db.scalar(def_q) or 0
        if open_crit > 0:
            ready = False
            reasons.append(f"{open_crit} open P0/P1 defect(s) blocking release.")

    if release.block_on_critical_sec:
        sec_q = (
            select(func.count())
            .select_from(QeSecurityFinding)
            .join(QeSecurityScan, QeSecurityFinding.scan_id == QeSecurityScan.id)
            .where(QeSecurityFinding.severity == "critical", QeSecurityFinding.status == "open")
        )
        if release.workspace_id is not None:
            sec_q = sec_q.where(QeSecurityScan.workspace_id == release.workspace_id)
        open_sec = db.scalar(sec_q) or 0
        if open_sec > 0:
            ready = False
            reasons.append(f"{open_sec} open critical security finding(s) blocking release.")

    if not reasons:
        reasons.append("All configured release quality gates passed.")

    release.gate_ready = ready
    release.gate_reasons = reasons
    db.commit()
    db.refresh(release)
    return release


def collect_infrastructure_metrics() -> dict:
    """Collect real host/DB/Redis measurements without fabricating unavailable metrics."""
    disk = shutil.disk_usage(os.getcwd())
    disk_used_pct = round((disk.used / disk.total) * 100.0, 2) if disk.total else None

    cpu_pct = None
    mem_pct = None
    try:
        import psutil  # type: ignore
        cpu_pct = psutil.cpu_percent(interval=0.1)
        mem_pct = psutil.virtual_memory().percent
    except ImportError:
        pass

    db_status = "healthy"
    db_latency_ms = None
    t0 = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        db_status = "critical"

    settings = get_settings()
    redis_status = "not_configured"
    if settings.redis_url:
        try:
            import redis  # type: ignore
            r = redis.from_url(settings.redis_url, socket_timeout=2)
            r.ping()
            redis_status = "healthy"
        except Exception:
            redis_status = "critical"

    return {
        "cpu_percent": cpu_pct if cpu_pct is not None else "unavailable (psutil not installed)",
        "memory_percent": mem_pct if mem_pct is not None else "unavailable (psutil not installed)",
        "disk_used_percent": disk_used_pct,
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "database_status": db_status,
        "database_ping_ms": db_latency_ms,
        "redis_status": redis_status,
        "measured_at": datetime.now(timezone.utc).isoformat(),
    }
