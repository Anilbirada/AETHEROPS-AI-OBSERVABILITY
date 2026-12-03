import random
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, hash_password, require_min_role
from app.models.auth import Membership, Organization, User, Workspace
from app.models.telemetry import AlertRule, EvalRun, Event
from app.services.alerting import evaluate_alert_rules
from app.services.detection import run_intelligent_detection

router = APIRouter(prefix="/api/v1/demo", tags=["Demo"])


def ensure_demo_admin(s: Session) -> Workspace:
    """Ensure the default demo admin user, organization, and Production workspace exist."""
    admin_user = s.scalar(select(User).where(User.email == "admin@aetherops.ai"))
    if not admin_user:
        admin_user = User(
            email="admin@aetherops.ai",
            full_name="AetherOps Admin",
            password_hash=hash_password("AetherOps@2026!"),
            is_active=True,
            is_verified=True,
            is_super_admin=True,
        )
        s.add(admin_user)
        s.flush()

    org = s.scalar(select(Organization).where(Organization.slug == "aetherops-enterprise"))
    if not org:
        org = Organization(name="AetherOps Enterprise", slug="aetherops-enterprise")
        s.add(org)
        s.flush()

    ws = s.scalar(select(Workspace).where(Workspace.organization_id == org.id, Workspace.slug == "production"))
    if not ws:
        ws = Workspace(organization_id=org.id, name="Production", slug="production")
        s.add(ws)
        s.flush()

    membership = s.scalar(
        select(Membership).where(Membership.user_id == admin_user.id, Membership.organization_id == org.id)
    )
    if not membership:
        s.add(Membership(user_id=admin_user.id, organization_id=org.id, role="org_owner"))

    s.commit()
    return ws


def seed_demo_workspace_data(s: Session, workspace_id: str | None) -> dict:
    """Populate demo telemetry, alert rules, eval runs, and incidents if workspace has no events."""
    count_q = select(func.count()).select_from(Event)
    if workspace_id is not None:
        count_q = count_q.where(Event.workspace_id == workspace_id)
    if s.scalar(count_q) > 0:
        return {"created": 0, "message": "Data already exists"}

    random.seed(17)
    now = datetime.now(timezone.utc)
    services = ["support-copilot", "claims-agent", "rag-knowledge", "sales-assistant"]
    models = ["gpt-4o-mini", "gpt-4.1", "claude-3.5-sonnet", "llama-3.1-70b"]
    provider_map = {
        "gpt-4o-mini": "openai",
        "gpt-4.1": "openai",
        "claude-3.5-sonnet": "anthropic",
        "llama-3.1-70b": "meta",
    }
    names = ["answer_customer", "retrieve_context", "summarize_case", "classify_intent", "generate_report"]

    for _ in range(180):
        bad = random.random() < 0.075
        model = random.choice(models)
        service = random.choice(services)
        trace_id = str(uuid.uuid4())[:12]
        s.add(
            Event(
                workspace_id=workspace_id,
                timestamp=now - timedelta(minutes=random.randint(0, 1440)),
                trace_id=trace_id,
                span_id=str(uuid.uuid4())[:12],
                service=service,
                application=service,
                environment="production" if random.random() > 0.12 else "staging",
                provider=provider_map[model],
                kind=random.choice(["llm", "retrieval", "tool", "chain"]),
                name=random.choice(names),
                model=model,
                status="error" if bad else "ok",
                latency_ms=round(random.uniform(150, 3900) + (1500 if bad else 0), 1),
                input_tokens=random.randint(100, 1800),
                output_tokens=random.randint(40, 800),
                cost_usd=round(random.uniform(0.0001, 0.018), 5),
                prompt="Provide a concise, accurate answer using the supplied context.",
                completion=(
                    "The request was processed with retrieved context and a structured response."
                    if not bad
                    else "Provider timeout while generating response."
                ),
                error_message="Upstream provider timeout" if bad else None,
                metadata_json={
                    "trace_id": trace_id,
                    "region": "ap-south-1",
                    "team": random.choice(["platform", "product", "operations"]),
                },
            )
        )

    alert_q = select(func.count()).select_from(AlertRule)
    if workspace_id is not None:
        alert_q = alert_q.where(AlertRule.workspace_id == workspace_id)
    if s.scalar(alert_q) == 0:
        s.add_all(
            [
                AlertRule(workspace_id=workspace_id, name="Error rate above 5%", metric="error_rate", condition="gt", threshold=5, severity="critical", enabled=True),
                AlertRule(workspace_id=workspace_id, name="P95 latency above 2s", metric="p95_latency_ms", condition="gt", threshold=2000, severity="warning", enabled=True),
                AlertRule(workspace_id=workspace_id, name="Spend above $25", metric="spend_usd", condition="gt", threshold=25, severity="warning", enabled=True),
            ]
        )

    eval_q = select(func.count()).select_from(EvalRun)
    if workspace_id is not None:
        eval_q = eval_q.where(EvalRun.workspace_id == workspace_id)
    if s.scalar(eval_q) == 0:
        s.add_all(
            [
                EvalRun(workspace_id=workspace_id, suite="RAG answer quality", model="gpt-4o-mini", quality=91.4, groundedness=88.2, safety=99.1),
                EvalRun(workspace_id=workspace_id, suite="Support regression", model="claude-3.5-sonnet", quality=94.2, groundedness=93.8, safety=98.7),
            ]
        )
    s.commit()

    try:
        evaluate_alert_rules(s, workspace_id=workspace_id)
        run_intelligent_detection(s, workspace_id=workspace_id)
    except Exception:
        pass

    return {"created": 180, "message": "Demo telemetry loaded"}


@router.post("/seed")
def seed_demo_data(ctx: TenantContext = Depends(get_tenant_context), s: Session = Depends(get_db)):
    require_min_role(ctx, "developer")
    ws = ensure_demo_admin(s)
    target_ws_id = ctx.workspace_id or ws.id
    return seed_demo_workspace_data(s, workspace_id=target_ws_id)
