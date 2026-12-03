from typing import Literal, Optional
from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    organization_name: Optional[str] = Field(default=None, max_length=160)


class LoginIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    mfa_code: Optional[str] = Field(default=None, max_length=12)


class RefreshIn(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class VerifyEmailIn(BaseModel):
    token: str = Field(..., min_length=10)


class ForgotPasswordIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordIn(BaseModel):
    token: str = Field(..., min_length=10)
    new_password: str = Field(..., min_length=8, max_length=128)


class MfaEnableIn(BaseModel):
    code: str = Field(..., min_length=6, max_length=12)


class OrgCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)


class WorkspaceCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    redact_pii: bool = True
    capture_prompts: bool = True


class MemberInviteIn(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    role: Literal["org_owner", "workspace_admin", "ai_engineer", "developer", "viewer"] = "developer"
    workspace_id: Optional[str] = None


class MemberUpdateIn(BaseModel):
    role: Literal["org_owner", "workspace_admin", "ai_engineer", "developer", "viewer"]


class ApiKeyCreateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    environment: str = Field(default="production", max_length=40)
    scopes: list[str] = Field(default_factory=lambda: ["ingest", "read"])
    expires_days: Optional[int] = Field(default=None, ge=1, le=3650)
