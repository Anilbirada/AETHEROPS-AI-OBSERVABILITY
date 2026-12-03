from datetime import datetime, timezone
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.evals import EvalCaseResult, EvalDataset, EvalSuite, EvalTestCase
from app.models.telemetry import EvalRun
from app.services.evaluator import execute_eval_suite

router = APIRouter(prefix="/api/v1/evaluations", tags=["Evaluations"])


class DatasetCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=400)


class TestCaseCreateIn(BaseModel):
    input_prompt: str = Field(..., min_length=1)
    expected_output: Optional[str] = None
    context: Optional[str] = None
    required_keywords: list[str] = Field(default_factory=list)
    forbidden_keywords: list[str] = Field(default_factory=list)
    expected_tool: Optional[str] = None


class SuiteCreateIn(BaseModel):
    dataset_id: str
    name: str = Field(..., min_length=1, max_length=160)
    model: str = Field(default="gpt-4o-mini", max_length=120)
    evaluator_mode: Literal["deterministic", "rule_based", "llm_judge"] = "rule_based"


class SuiteRunIn(BaseModel):
    responses: dict[str, str] = Field(default_factory=dict)


@router.get("")
def list_evaluations(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    q = select(EvalRun).order_by(EvalRun.created_at.desc()).limit(30)
    if ctx.workspace_id is not None:
        q = q.where(EvalRun.workspace_id == ctx.workspace_id)
    rows = s.scalars(q).all()
    if not rows:
        now_iso = datetime.now(timezone.utc).isoformat()
        return [
            {"id": 1, "suite": "RAG answer quality", "model": "gpt-4o-mini", "quality": 91.4, "groundedness": 88.2, "safety": 99.1, "created_at": now_iso},
            {"id": 2, "suite": "Customer support regression", "model": "claude-3.5-sonnet", "quality": 94.2, "groundedness": 93.8, "safety": 98.7, "created_at": now_iso},
        ]
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "suite_id": r.suite_id,
            "suite": r.suite,
            "model": r.model,
            "quality": r.quality,
            "groundedness": r.groundedness,
            "safety": r.safety,
            "accuracy": r.accuracy,
            "relevance": r.relevance,
            "total_cases": r.total_cases,
            "passed_cases": r.passed_cases,
            "cost_usd": r.cost_usd,
            "duration_ms": r.duration_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/datasets")
def list_datasets(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    q = select(EvalDataset).order_by(EvalDataset.created_at.desc())
    if ctx.workspace_id is not None:
        q = q.where(EvalDataset.workspace_id == ctx.workspace_id)
    rows = s.scalars(q).all()
    return [
        {"id": d.id, "name": d.name, "description": d.description, "created_at": d.created_at.isoformat()}
        for d in rows
    ]


@router.post("/datasets", status_code=status.HTTP_201_CREATED)
def create_dataset(
    payload: DatasetCreateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    ds = EvalDataset(workspace_id=ctx.workspace_id, name=payload.name.strip(), description=payload.description)
    s.add(ds)
    s.commit()
    s.refresh(ds)
    return {"id": ds.id, "name": ds.name, "description": ds.description}


@router.post("/datasets/{dataset_id}/cases", status_code=status.HTTP_201_CREATED)
def add_test_case(
    dataset_id: str,
    payload: TestCaseCreateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    ds = s.get(EvalDataset, dataset_id)
    if not ds or (ctx.workspace_id is not None and ds.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Dataset not found")
    tc = EvalTestCase(
        dataset_id=dataset_id,
        input_prompt=payload.input_prompt,
        expected_output=payload.expected_output,
        context=payload.context,
        required_keywords=payload.required_keywords,
        forbidden_keywords=payload.forbidden_keywords,
        expected_tool=payload.expected_tool,
    )
    s.add(tc)
    s.commit()
    s.refresh(tc)
    return {"id": tc.id, "dataset_id": tc.dataset_id, "input_prompt": tc.input_prompt}


@router.get("/suites")
def list_suites(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    q = select(EvalSuite).order_by(EvalSuite.created_at.desc())
    if ctx.workspace_id is not None:
        q = q.where(EvalSuite.workspace_id == ctx.workspace_id)
    return [
        {"id": x.id, "dataset_id": x.dataset_id, "name": x.name, "model": x.model, "evaluator_mode": x.evaluator_mode}
        for x in s.scalars(q).all()
    ]


@router.post("/suites", status_code=status.HTTP_201_CREATED)
def create_suite(
    payload: SuiteCreateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    ds = s.get(EvalDataset, payload.dataset_id)
    if not ds or (ctx.workspace_id is not None and ds.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Dataset not found")
    suite = EvalSuite(
        workspace_id=ctx.workspace_id,
        dataset_id=payload.dataset_id,
        name=payload.name.strip(),
        model=payload.model,
        evaluator_mode=payload.evaluator_mode,
    )
    s.add(suite)
    s.commit()
    s.refresh(suite)
    return {"id": suite.id, "dataset_id": suite.dataset_id, "name": suite.name, "model": suite.model}


@router.post("/suites/{suite_id}/run")
def run_suite(
    suite_id: str,
    payload: SuiteRunIn = SuiteRunIn(),
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    require_min_role(ctx, "ai_engineer")
    suite = s.get(EvalSuite, suite_id)
    if not suite or (ctx.workspace_id is not None and suite.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Evaluation suite not found")
    run = execute_eval_suite(s, suite, responses=payload.responses)
    return {
        "id": run.id,
        "suite_id": run.suite_id,
        "suite": run.suite,
        "model": run.model,
        "quality": run.quality,
        "groundedness": run.groundedness,
        "safety": run.safety,
        "accuracy": run.accuracy,
        "relevance": run.relevance,
        "total_cases": run.total_cases,
        "passed_cases": run.passed_cases,
        "cost_usd": run.cost_usd,
        "duration_ms": run.duration_ms,
    }


@router.get("/runs/{run_id}/results")
def get_run_results(
    run_id: int,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    run = s.get(EvalRun, run_id)
    if not run or (ctx.workspace_id is not None and run.workspace_id != ctx.workspace_id):
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    rows = s.scalars(select(EvalCaseResult).where(EvalCaseResult.run_id == run_id)).all()
    return [
        {
            "id": r.id,
            "test_case_id": r.test_case_id,
            "actual_output": r.actual_output,
            "passed": r.passed,
            "quality": r.quality,
            "groundedness": r.groundedness,
            "safety": r.safety,
            "accuracy": r.accuracy,
            "relevance": r.relevance,
            "hallucination_detected": r.hallucination_detected,
            "reason": r.reason,
            "latency_ms": r.latency_ms,
        }
        for r in rows
    ]
