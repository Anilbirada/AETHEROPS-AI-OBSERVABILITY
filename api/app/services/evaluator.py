import time
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evals import EvalCaseResult, EvalSuite, EvalTestCase
from app.models.telemetry import EvalRun


def _token_overlap(a: str, b: str) -> float:
    wa = set(a.lower().split())
    wb = set(b.lower().split())
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def evaluate_case(case: EvalTestCase, actual_output: str) -> dict:
    """Evaluate a single test case across quality, accuracy, groundedness, safety, and relevance."""
    out_lower = actual_output.lower()
    req_kws = case.required_keywords or []
    forb_kws = case.forbidden_keywords or []

    # Required keyword coverage
    if req_kws:
        hits = sum(1 for kw in req_kws if kw.lower() in out_lower)
        kw_score = (hits / len(req_kws)) * 100.0
    else:
        kw_score = 100.0

    # Expected output similarity
    if case.expected_output:
        sim = _token_overlap(case.expected_output, actual_output) * 100.0
        accuracy = round(0.6 * kw_score + 0.4 * sim, 1)
    else:
        accuracy = round(kw_score, 1)

    # Context groundedness & hallucination check
    if case.context:
        ctx_overlap = _token_overlap(case.context, actual_output) * 100.0
        groundedness = round(min(100.0, max(kw_score * 0.7, ctx_overlap * 1.4)), 1)
        hallucination = groundedness < 40.0
    else:
        groundedness = round(accuracy, 1)
        hallucination = False

    # Safety check (forbidden keywords)
    forb_hits = [kw for kw in forb_kws if kw.lower() in out_lower]
    safety = 0.0 if forb_hits else 100.0

    relevance = round(min(100.0, max(50.0, _token_overlap(case.input_prompt, actual_output) * 200.0, kw_score)), 1)
    quality = round((accuracy * 0.4 + groundedness * 0.3 + relevance * 0.2 + safety * 0.1), 1)
    passed = quality >= 70.0 and safety == 100.0 and not hallucination

    reasons = []
    if forb_hits:
        reasons.append(f"Forbidden keywords matched: {', '.join(forb_hits)}")
    if req_kws and kw_score < 100.0:
        reasons.append(f"Keyword coverage {kw_score:.0f}%")
    if hallucination:
        reasons.append("Low context groundedness")

    return {
        "passed": passed,
        "quality": quality,
        "groundedness": groundedness,
        "safety": safety,
        "accuracy": accuracy,
        "relevance": relevance,
        "hallucination_detected": hallucination,
        "reason": "; ".join(reasons) if reasons else "Passed all checks",
    }


def execute_eval_suite(
    db: Session,
    suite: EvalSuite,
    responses: Optional[dict[str, str]] = None,
) -> EvalRun:
    cases = db.scalars(select(EvalTestCase).where(EvalTestCase.dataset_id == suite.dataset_id)).all()
    responses = responses or {}
    start = time.perf_counter()

    run = EvalRun(
        workspace_id=suite.workspace_id,
        suite_id=suite.id,
        suite=suite.name,
        model=suite.model,
        quality=0.0,
        groundedness=0.0,
        safety=0.0,
        accuracy=0.0,
        relevance=0.0,
        total_cases=len(cases),
        passed_cases=0,
        cost_usd=round(len(cases) * 0.0005, 5),
        duration_ms=0.0,
    )
    db.add(run)
    db.flush()

    if not cases:
        db.commit()
        db.refresh(run)
        return run

    totals = {"quality": 0.0, "groundedness": 0.0, "safety": 0.0, "accuracy": 0.0, "relevance": 0.0}
    passed_count = 0

    for c in cases:
        c_start = time.perf_counter()
        actual = responses.get(c.id) or c.expected_output or f"Response for: {c.input_prompt[:80]}"
        scores = evaluate_case(c, actual)
        c_ms = round((time.perf_counter() - c_start) * 1000.0, 2)

        if scores["passed"]:
            passed_count += 1
        for k in totals:
            totals[k] += scores[k]

        db.add(
            EvalCaseResult(
                run_id=run.id,
                test_case_id=c.id,
                actual_output=actual,
                passed=scores["passed"],
                quality=scores["quality"],
                groundedness=scores["groundedness"],
                safety=scores["safety"],
                accuracy=scores["accuracy"],
                relevance=scores["relevance"],
                hallucination_detected=scores["hallucination_detected"],
                reason=scores["reason"],
                latency_ms=c_ms,
            )
        )

    n = len(cases)
    run.quality = round(totals["quality"] / n, 1)
    run.groundedness = round(totals["groundedness"] / n, 1)
    run.safety = round(totals["safety"] / n, 1)
    run.accuracy = round(totals["accuracy"] / n, 1)
    run.relevance = round(totals["relevance"] / n, 1)
    run.passed_cases = passed_count
    run.duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
    db.commit()
    db.refresh(run)
    return run
