import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.auth import (
    AuditLog,
    Membership,
    Organization,
    ROLE_HIERARCHY,
    User,
    Workspace,
)
from app.schemas.auth import MemberInviteIn, MemberUpdateIn, OrgCreateIn, WorkspaceCreateIn
from app.services.audit import record_audit_log

router = APIRouter(prefix="/api/v1/orgs", tags=["Organizations & Workspaces"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "ws"
    return f"{base}-{secrets.token_hex(3)}"


def _require_org_role(db: Session, user: User, org_id: str, min_role: str) -> str:
    if user.is_super_admin:
        return "super_admin"
    rows = db.scalars(
        select(Membership).where(Membership.user_id == user.id, Membership.organization_id == org_id)
    ).all()
    if not rows:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this organization")
    best = max((ROLE_HIERARCHY.get(r.role, 0) for r in rows), default=0)
    if best < ROLE_HIERARCHY.get(min_role, 0):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requires '{min_role}' role")
    return next(r.role for r in rows if ROLE_HIERARCHY.get(r.role, 0) == best)


@router.get("")
def list_orgs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.is_super_admin:
        orgs = db.scalars(select(Organization)).all()
    else:
        org_ids = db.scalars(select(Membership.organization_id).where(Membership.user_id == user.id)).all()
        orgs = db.scalars(select(Organization).where(Organization.id.in_(org_ids))).all() if org_ids else []
    return [{"id": o.id, "name": o.name, "slug": o.slug, "created_at": o.created_at.isoformat()} for o in orgs]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_org(payload: OrgCreateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    org = Organization(name=payload.name.strip(), slug=_slugify(payload.name))
    db.add(org)
    db.flush()
    ws = Workspace(organization_id=org.id, name="Production", slug="production")
    db.add(ws)
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=org.id, role="org_owner"))
    record_audit_log(db, "org.created", "organization", org.id, user_id=user.id, organization_id=org.id)
    db.commit()
    return {"id": org.id, "name": org.name, "slug": org.slug, "default_workspace_id": ws.id}


@router.get("/{org_id}/workspaces")
def list_workspaces(org_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_org_role(db, user, org_id, "viewer")
    rows = db.scalars(select(Workspace).where(Workspace.organization_id == org_id)).all()
    return [
        {
            "id": w.id,
            "organization_id": w.organization_id,
            "name": w.name,
            "slug": w.slug,
            "redact_pii": w.redact_pii,
            "capture_prompts": w.capture_prompts,
        }
        for w in rows
    ]


@router.post("/{org_id}/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    org_id: str,
    payload: WorkspaceCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_org_role(db, user, org_id, "workspace_admin")
    ws = Workspace(
        organization_id=org_id,
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        redact_pii=payload.redact_pii,
        capture_prompts=payload.capture_prompts,
    )
    db.add(ws)
    db.flush()
    record_audit_log(db, "workspace.created", "workspace", ws.id, user_id=user.id, organization_id=org_id, workspace_id=ws.id)
    db.commit()
    return {"id": ws.id, "organization_id": ws.organization_id, "name": ws.name, "slug": ws.slug}


@router.get("/{org_id}/members")
def list_members(org_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_org_role(db, user, org_id, "viewer")
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == org_id)
    ).all()
    return [
        {
            "id": m.id,
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "workspace_id": m.workspace_id,
            "role": m.role,
        }
        for m, u in rows
    ]


@router.post("/{org_id}/members", status_code=status.HTTP_201_CREATED)
def invite_member(
    org_id: str,
    payload: MemberInviteIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_org_role(db, user, org_id, "workspace_admin")
    target = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if not target:
        raise HTTPException(status_code=404, detail="User with this email not found")
    existing = db.scalar(
        select(Membership).where(
            Membership.user_id == target.id,
            Membership.organization_id == org_id,
            Membership.workspace_id == payload.workspace_id,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Membership already exists")
    m = Membership(
        user_id=target.id,
        organization_id=org_id,
        workspace_id=payload.workspace_id,
        role=payload.role,
    )
    db.add(m)
    db.flush()
    record_audit_log(
        db, "member.added", "membership", m.id, user_id=user.id, organization_id=org_id, details={"role": payload.role}
    )
    db.commit()
    return {"id": m.id, "user_id": target.id, "email": target.email, "role": m.role}


@router.patch("/{org_id}/members/{member_id}")
def update_member(
    org_id: str,
    member_id: str,
    payload: MemberUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_org_role(db, user, org_id, "org_owner")
    m = db.get(Membership, member_id)
    if not m or m.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Membership not found")
    m.role = payload.role
    record_audit_log(
        db, "member.updated", "membership", m.id, user_id=user.id, organization_id=org_id, details={"role": payload.role}
    )
    db.commit()
    return {"id": m.id, "role": m.role}


@router.delete("/{org_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    org_id: str,
    member_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_org_role(db, user, org_id, "org_owner")
    m = db.get(Membership, member_id)
    if not m or m.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Membership not found")
    db.delete(m)
    record_audit_log(db, "member.removed", "membership", member_id, user_id=user.id, organization_id=org_id)
    db.commit()
    return None


@router.get("/{org_id}/audit-logs")
def list_audit_logs(org_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_org_role(db, user, org_id, "workspace_admin")
    rows = db.scalars(
        select(AuditLog).where(AuditLog.organization_id == org_id).order_by(AuditLog.created_at.desc()).limit(100)
    ).all()
    return [
        {
            "id": a.id,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "user_id": a.user_id,
            "details": a.details,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]
