from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import generate_api_key, get_current_user, resolve_user_workspace_role
from app.models.auth import ApiKey, ROLE_HIERARCHY, User
from app.schemas.auth import ApiKeyCreateIn
from app.services.audit import record_audit_log

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}/api-keys", tags=["API Keys"])


def _authorize_workspace_key_admin(db: Session, user: User, workspace_id: str, min_role: str = "workspace_admin") -> str:
    org_id, _, role = resolve_user_workspace_role(db, user, workspace_id)
    if ROLE_HIERARCHY.get(role, 0) < ROLE_HIERARCHY.get(min_role, 0):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requires '{min_role}' role")
    return org_id or ""


@router.get("")
def list_api_keys(workspace_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _authorize_workspace_key_admin(db, user, workspace_id, "developer")
    rows = db.scalars(
        select(ApiKey).where(ApiKey.workspace_id == workspace_id).order_by(ApiKey.created_at.desc())
    ).all()
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "environment": k.environment,
            "expires_at": k.expires_at.isoformat() if k.expires_at else None,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "revoked_at": k.revoked_at.isoformat() if k.revoked_at else None,
            "created_at": k.created_at.isoformat(),
        }
        for k in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_api_key(
    workspace_id: str,
    payload: ApiKeyCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = _authorize_workspace_key_admin(db, user, workspace_id, "workspace_admin")
    raw_key, prefix, key_hash = generate_api_key()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=payload.expires_days) if payload.expires_days else None
    )
    rec = ApiKey(
        workspace_id=workspace_id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
        environment=payload.environment,
        expires_at=expires_at,
        created_by=user.id,
    )
    db.add(rec)
    db.flush()
    record_audit_log(
        db, "api_key.created", "api_key", rec.id, user_id=user.id, organization_id=org_id, workspace_id=workspace_id
    )
    db.commit()
    return {
        "id": rec.id,
        "name": rec.name,
        "key": raw_key,  # Returned once on creation
        "key_prefix": rec.key_prefix,
        "scopes": rec.scopes,
        "environment": rec.environment,
        "expires_at": rec.expires_at.isoformat() if rec.expires_at else None,
    }


@router.post("/{key_id}/rotate")
def rotate_api_key(
    workspace_id: str,
    key_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = _authorize_workspace_key_admin(db, user, workspace_id, "workspace_admin")
    old = db.get(ApiKey, key_id)
    if not old or old.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="API key not found")
    old.revoked_at = datetime.now(timezone.utc)

    raw_key, prefix, key_hash = generate_api_key()
    new_rec = ApiKey(
        workspace_id=workspace_id,
        name=old.name,
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=old.scopes,
        environment=old.environment,
        expires_at=old.expires_at,
        created_by=user.id,
    )
    db.add(new_rec)
    db.flush()
    record_audit_log(
        db, "api_key.rotated", "api_key", new_rec.id, user_id=user.id, organization_id=org_id, workspace_id=workspace_id
    )
    db.commit()
    return {
        "id": new_rec.id,
        "name": new_rec.name,
        "key": raw_key,
        "key_prefix": new_rec.key_prefix,
        "rotated_from": old.id,
    }


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    workspace_id: str,
    key_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org_id = _authorize_workspace_key_admin(db, user, workspace_id, "workspace_admin")
    rec = db.get(ApiKey, key_id)
    if not rec or rec.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="API key not found")
    rec.revoked_at = datetime.now(timezone.utc)
    record_audit_log(
        db, "api_key.revoked", "api_key", rec.id, user_id=user.id, organization_id=org_id, workspace_id=workspace_id
    )
    db.commit()
    return None
