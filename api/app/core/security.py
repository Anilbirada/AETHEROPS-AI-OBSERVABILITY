import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.auth import ApiKey, Membership, ROLE_HIERARCHY, User, Workspace


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, key_prefix, key_hash)."""
    raw = "aeth_" + secrets.token_urlsafe(32)
    return raw, raw[:12], hash_token(raw)


def create_access_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "email": user.email,
        "is_super_admin": user.is_super_admin,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        if payload.get("type") != "access":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Access token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")


@dataclass
class TenantContext:
    user: Optional[User] = None
    organization_id: Optional[str] = None
    workspace_id: Optional[str] = None
    role: str = "viewer"
    api_key: Optional[ApiKey] = None
    is_authenticated: bool = False


def resolve_user_workspace_role(
    db: Session,
    user: User,
    requested_workspace_id: Optional[str],
) -> tuple[Optional[str], Optional[str], str]:
    """Resolve (organization_id, workspace_id, role) for a user, enforcing membership."""
    if requested_workspace_id:
        ws = db.get(Workspace, requested_workspace_id)
        if not ws:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        if user.is_super_admin:
            return ws.organization_id, ws.id, "super_admin"

        memberships = db.scalars(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.organization_id == ws.organization_id,
            )
        ).all()
        best_role: Optional[str] = None
        for m in memberships:
            if m.workspace_id is None or m.workspace_id == ws.id:
                if best_role is None or ROLE_HIERARCHY.get(m.role, 0) > ROLE_HIERARCHY.get(best_role, 0):
                    best_role = m.role
        if not best_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this workspace",
            )
        return ws.organization_id, ws.id, best_role

    # Default workspace: pick user's first membership
    if user.is_super_admin:
        ws = db.scalar(select(Workspace).limit(1))
        if ws:
            return ws.organization_id, ws.id, "super_admin"
        return None, None, "super_admin"

    m = db.scalar(select(Membership).where(Membership.user_id == user.id))
    if not m:
        return None, None, "viewer"
    if m.workspace_id:
        return m.organization_id, m.workspace_id, m.role
    ws = db.scalar(select(Workspace).where(Workspace.organization_id == m.organization_id))
    return m.organization_id, (ws.id if ws else None), m.role


def get_current_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    token = authorization[7:].strip()
    payload = decode_access_token(token)
    user = db.get(User, payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
    return user


def get_tenant_context(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> TenantContext:
    settings = get_settings()

    # 1. Check API Key (X-API-Key or Bearer aeth_...)
    candidate_key = x_api_key
    if not candidate_key and authorization and authorization.lower().startswith("bearer aeth_"):
        candidate_key = authorization[7:].strip()

    if candidate_key:
        if settings.ingest_api_keys and candidate_key in settings.ingest_api_keys:
            return TenantContext(workspace_id=x_workspace_id, role="ai_engineer", is_authenticated=True)
        key_rec = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_token(candidate_key)))
        if not key_rec or key_rec.revoked_at is not None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")
        if key_rec.expires_at is not None:
            exp = key_rec.expires_at if key_rec.expires_at.tzinfo else key_rec.expires_at.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc):
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="API key expired")
        ws = db.get(Workspace, key_rec.workspace_id)
        key_rec.last_used_at = datetime.now(timezone.utc)
        db.commit()
        return TenantContext(
            organization_id=ws.organization_id if ws else None,
            workspace_id=key_rec.workspace_id,
            role="ai_engineer",
            api_key=key_rec,
            is_authenticated=True,
        )

    # 2. Check JWT Bearer token
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        payload = decode_access_token(token)
        user = db.get(User, payload.get("sub"))
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
        org_id, ws_id, role = resolve_user_workspace_role(db, user, x_workspace_id)
        return TenantContext(
            user=user,
            organization_id=org_id,
            workspace_id=ws_id,
            role=role,
            is_authenticated=True,
        )

    # 3. Unauthenticated request
    if settings.ingest_api_keys or settings.auth_required:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

    return TenantContext(workspace_id=None, organization_id=None, role="org_owner", is_authenticated=False)


def require_min_role(ctx: TenantContext, min_role: str) -> None:
    if not ctx.is_authenticated:
        return
    if ROLE_HIERARCHY.get(ctx.role, 0) < ROLE_HIERARCHY.get(min_role, 0):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires at least '{min_role}' role",
        )


def verify_ingest_api_key(
    ctx: TenantContext = Depends(get_tenant_context),
) -> TenantContext:
    require_min_role(ctx, "developer")
    return ctx
