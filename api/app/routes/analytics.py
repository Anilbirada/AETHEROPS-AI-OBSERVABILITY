from typing import Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context
from app.services.analytics import get_breakdown_metrics, get_overview_metrics

router = APIRouter(prefix="/api/v1", tags=["Analytics"])


@router.get("/overview")
def overview(
    time_range: Optional[str] = None,
    service: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    return get_overview_metrics(s, time_range=time_range, service=service, workspace_id=ctx.workspace_id)


@router.get("/breakdown")
def breakdown(
    time_range: Optional[str] = None,
    ctx: TenantContext = Depends(get_tenant_context),
    s: Session = Depends(get_db),
):
    return get_breakdown_metrics(s, time_range=time_range, workspace_id=ctx.workspace_id)
