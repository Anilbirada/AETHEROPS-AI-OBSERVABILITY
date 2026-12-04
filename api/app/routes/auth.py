import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    hash_token,
    resolve_user_workspace_role,
    verify_password,
)
from app.models.auth import (
    AuthToken,
    Membership,
    Organization,
    RefreshSession,
    User,
    Workspace,
)
from app.schemas.auth import (
    ForgotPasswordIn,
    LoginIn,
    MfaEnableIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    VerifyEmailIn,
)
from app.services.audit import record_audit_log

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "org"
    return f"{base}-{secrets.token_hex(3)}"


def _issue_session_tokens(db: Session, user: User, request: Request) -> dict:
    settings = get_settings()
    access_token = create_access_token(user)
    raw_refresh = secrets.token_urlsafe(48)
    session = RefreshSession(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        user_agent=(request.headers.get("user-agent") or "")[:300],
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    )
    db.add(session)
    db.commit()
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(status_code=422, detail="Please enter a valid email address")
    full_name = payload.full_name.strip()
    if not full_name:
        raise HTTPException(status_code=422, detail="Full name is required")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email already registered")

    try:
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(payload.password),
            is_active=True,
            is_verified=False,
        )
        db.add(user)
        db.flush()

        org_name = (payload.organization_name or f"{user.full_name}'s Organization").strip()
        org = Organization(name=org_name, slug=_slugify(org_name))
        db.add(org)
        db.flush()

        ws = Workspace(organization_id=org.id, name="Production", slug="production")
        db.add(ws)
        db.flush()

        membership = Membership(
            user_id=user.id,
            organization_id=org.id,
            workspace_id=None,
            role="org_owner",
        )
        db.add(membership)

        raw_verify = secrets.token_urlsafe(32)
        db.add(
            AuthToken(
                user_id=user.id,
                purpose="verify_email",
                token_hash=hash_token(raw_verify),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
            )
        )
        record_audit_log(
            db,
            action="user.registered",
            resource_type="user",
            resource_id=user.id,
            user_id=user.id,
            organization_id=org.id,
            workspace_id=ws.id,
        )
        tokens = _issue_session_tokens(db, user, request)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Registration failed due to a server database error")

    return {
        **tokens,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "is_verified": user.is_verified,
        },
        "organization": {"id": org.id, "name": org.name, "slug": org.slug},
        "workspace": {"id": ws.id, "name": ws.name, "slug": ws.slug},
        "verification_token": raw_verify,
    }


@router.post("/login")
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    if user.mfa_enabled:
        if not payload.mfa_code or not user.mfa_secret:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="MFA code required")
        totp = pyotp.TOTP(user.mfa_secret)
        if not totp.verify(payload.mfa_code, valid_window=1):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code")

    record_audit_log(db, action="user.login", resource_type="user", resource_id=user.id, user_id=user.id)
    tokens = _issue_session_tokens(db, user, request)
    org_id, ws_id, role = resolve_user_workspace_role(db, user, None)
    return {
        **tokens,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "is_verified": user.is_verified,
            "mfa_enabled": user.mfa_enabled,
        },
        "organization": {"id": org_id} if org_id else None,
        "workspace": {"id": ws_id} if ws_id else None,
        "role": role,
    }


@router.post("/refresh")
def refresh_tokens(payload: RefreshIn, request: Request, db: Session = Depends(get_db)):
    token_h = hash_token(payload.refresh_token)
    sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == token_h))
    if not sess:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    # Reuse detection: if already revoked, revoke all active sessions for this user
    if sess.revoked_at is not None:
        now = datetime.now(timezone.utc)
        active = db.scalars(
            select(RefreshSession).where(RefreshSession.user_id == sess.user_id, RefreshSession.revoked_at.is_(None))
        ).all()
        for s in active:
            s.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected")

    exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    if exp <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.get(User, sess.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    # Rotate: revoke old session and issue a new pair
    sess.revoked_at = datetime.now(timezone.utc)
    return _issue_session_tokens(db, user, request)


@router.post("/logout")
def logout(payload: RefreshIn, db: Session = Depends(get_db)):
    sess = db.scalar(select(RefreshSession).where(RefreshSession.token_hash == hash_token(payload.refresh_token)))
    if sess and sess.revoked_at is None:
        sess.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"logged_out": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    org_ids = list({m.organization_id for m in memberships})
    orgs = db.scalars(select(Organization).where(Organization.id.in_(org_ids))).all() if org_ids else []
    workspaces = (
        db.scalars(select(Workspace).where(Workspace.organization_id.in_(org_ids))).all() if org_ids else []
    )
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_verified": user.is_verified,
        "is_super_admin": user.is_super_admin,
        "mfa_enabled": user.mfa_enabled,
        "organizations": [{"id": o.id, "name": o.name, "slug": o.slug} for o in orgs],
        "workspaces": [
            {"id": w.id, "organization_id": w.organization_id, "name": w.name, "slug": w.slug} for w in workspaces
        ],
        "memberships": [
            {"id": m.id, "organization_id": m.organization_id, "workspace_id": m.workspace_id, "role": m.role}
            for m in memberships
        ],
    }


@router.post("/verify-email")
def verify_email(payload: VerifyEmailIn, db: Session = Depends(get_db)):
    rec = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(payload.token),
            AuthToken.purpose == "verify_email",
            AuthToken.used_at.is_(None),
        )
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or used verification token")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Verification token expired")
    user = db.get(User, rec.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_verified = True
    rec.used_at = datetime.now(timezone.utc)
    db.commit()
    return {"verified": True}


@router.post("/resend-verification")
def resend_verification(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or user.is_verified:
        return {"sent": True}
    raw_verify = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            purpose="verify_email",
            token_hash=hash_token(raw_verify),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db.commit()
    return {"sent": True, "verification_token": raw_verify}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        return {"requested": True}
    raw = secrets.token_urlsafe(32)
    db.add(
        AuthToken(
            user_id=user.id,
            purpose="reset_password",
            token_hash=hash_token(raw),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
    )
    db.commit()
    return {"requested": True, "reset_token": raw}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    rec = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(payload.token),
            AuthToken.purpose == "reset_password",
            AuthToken.used_at.is_(None),
        )
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or used reset token")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset token expired")
    user = db.get(User, rec.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.password_hash = hash_password(payload.new_password)
    rec.used_at = datetime.now(timezone.utc)
    # Revoke active sessions on password reset
    now = datetime.now(timezone.utc)
    for s in db.scalars(
        select(RefreshSession).where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
    ).all():
        s.revoked_at = now
    db.commit()
    return {"password_reset": True}


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = pyotp.random_base32()
    user.mfa_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="AetherOps")
    return {"secret": secret, "provisioning_uri": uri}


@router.post("/mfa/enable")
def mfa_enable(payload: MfaEnableIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA setup not initiated")
    if not pyotp.TOTP(user.mfa_secret).verify(payload.code, valid_window=1):
        raise HTTPException(status_code=400, detail="Invalid MFA code")
    user.mfa_enabled = True
    db.commit()
    return {"mfa_enabled": True}


@router.get("/sessions")
def list_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .order_by(RefreshSession.created_at.desc())
    ).all()
    return [
        {
            "id": s.id,
            "user_agent": s.user_agent,
            "ip_address": s.ip_address,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
        }
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(session_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sess = db.get(RefreshSession, session_id)
    if not sess or sess.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    sess.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return None


@router.get("/oauth/google/url")
def google_oauth_url():
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=501, detail="Google OAuth is not configured (GOOGLE_CLIENT_ID missing)")
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
    }
    return {"url": f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"}


@router.post("/oauth/google/callback")
async def google_oauth_callback(code: str, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=501, detail="Google OAuth is not configured")
    async with httpx.AsyncClient(timeout=15) as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_res.status_code != 200:
            raise HTTPException(status_code=400, detail="Google token exchange failed")
        access_tok = token_res.json().get("access_token")
        info_res = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_tok}"},
        )
        if info_res.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch Google profile")
        info = info_res.json()

    email = (info.get("email") or "").lower()
    if not email:
        raise HTTPException(status_code=400, detail="Google profile missing email")
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(
            email=email,
            full_name=info.get("name") or email.split("@")[0],
            is_verified=bool(info.get("email_verified", True)),
            oauth_provider="google",
            oauth_sub=info.get("sub"),
            avatar_url=info.get("picture"),
        )
        db.add(user)
        db.flush()
        org = Organization(name=f"{user.full_name}'s Org", slug=_slugify(user.full_name))
        db.add(org)
        db.flush()
        ws = Workspace(organization_id=org.id, name="Production", slug="production")
        db.add(ws)
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role="org_owner"))
        db.commit()

    return _issue_session_tokens(db, user, request)
