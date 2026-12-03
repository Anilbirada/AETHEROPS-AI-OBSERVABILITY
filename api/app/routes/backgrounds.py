import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import TenantContext, get_tenant_context, require_min_role
from app.models.backgrounds import BackgroundAsset, BackgroundConfig

router = APIRouter(tags=["Backgrounds"])

UPLOAD_DIR = Path(os.getenv("BACKGROUND_UPLOAD_DIR", "./uploads/backgrounds")).resolve()
ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".svg", ".mp4", ".webm"}
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_ACTIVE_BACKGROUNDS = 10

DEFAULT_SCENES = [
    ("Artificial Intelligence", "Cinematic neural network & digital brain visualization", "/backgrounds/bg-01.svg", "kenburns"),
    ("Agentic AI", "Autonomous connected AI agents & holographic interfaces", "/backgrounds/bg-02.svg", "parallax"),
    ("Neural Networks", "3D neural mesh with luminous connections & particles", "/backgrounds/bg-03.svg", "kenburns"),
    ("Quantum Technology", "Futuristic quantum structures & glowing digital fields", "/backgrounds/bg-04.svg", "drift"),
    ("Advanced Data Intelligence", "High-throughput telemetry streams & analytical lattices", "/backgrounds/bg-05.svg", "parallax"),
    ("AI Robotics", "Autonomous robotic intelligence & precision engineering", "/backgrounds/bg-06.svg", "kenburns"),
    ("Generative AI", "Luminous geometric forms & generative pattern synthesis", "/backgrounds/bg-07.svg", "drift"),
    ("Cloud Intelligence", "Distributed cloud compute & interconnected nodes", "/backgrounds/bg-08.svg", "parallax"),
    ("AI Security", "Intelligent zero-trust shields & encrypted neural perimeters", "/backgrounds/bg-09.svg", "kenburns"),
    ("AI Observability", "Distributed tracing, real-time telemetry & system analytics", "/backgrounds/bg-10.svg", "kenburns"),
]


def _ensure_defaults(db: Session) -> BackgroundConfig:
    cfg = db.get(BackgroundConfig, 1)
    if not cfg:
        cfg = BackgroundConfig(id=1)
        db.add(cfg)
        db.flush()

    if db.scalar(select(func.count()).select_from(BackgroundAsset)) == 0:
        for idx, (name, desc, url, anim) in enumerate(DEFAULT_SCENES):
            db.add(
                BackgroundAsset(
                    image_url=url,
                    asset_type="image",
                    display_name=name,
                    description=desc,
                    display_order=idx,
                    is_active=True,
                    assigned_page="all",
                    animation_type=anim,
                )
            )
    db.commit()
    db.refresh(cfg)
    return cfg


def _bg_dict(b: BackgroundAsset) -> dict:
    return {
        "id": b.id,
        "image_url": b.image_url,
        "asset_type": b.asset_type,
        "display_name": b.display_name,
        "description": b.description,
        "display_order": b.display_order,
        "is_active": b.is_active,
        "assigned_page": b.assigned_page,
        "animation_type": b.animation_type,
        "transition_duration_ms": b.transition_duration_ms,
        "overlay_opacity": b.overlay_opacity,
        "blur_px": b.blur_px,
        "created_at": b.created_at.isoformat(),
    }


def _cfg_dict(c: BackgroundConfig) -> dict:
    return {
        "slideshow_duration_ms": c.slideshow_duration_ms,
        "transition_speed_ms": c.transition_speed_ms,
        "overlay_opacity": c.overlay_opacity,
        "blur_intensity_px": c.blur_intensity_px,
        "animations_enabled": c.animations_enabled,
    }


class BackgroundUpdateIn(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=400)
    image_url: Optional[str] = Field(default=None, max_length=500)
    assigned_page: Optional[str] = Field(default=None, max_length=60)
    animation_type: Optional[str] = Field(default=None, max_length=32)
    transition_duration_ms: Optional[int] = Field(default=None, ge=200, le=10000)
    overlay_opacity: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    blur_px: Optional[int] = Field(default=None, ge=0, le=40)
    is_active: Optional[bool] = None


class ReorderIn(BaseModel):
    ids: list[str] = Field(..., min_length=1)


class ConfigUpdateIn(BaseModel):
    slideshow_duration_ms: Optional[int] = Field(default=None, ge=3000, le=60000)
    transition_speed_ms: Optional[int] = Field(default=None, ge=300, le=5000)
    overlay_opacity: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    blur_intensity_px: Optional[int] = Field(default=None, ge=0, le=40)
    animations_enabled: Optional[bool] = None


@router.get("/api/v1/backgrounds")
def list_backgrounds(db: Session = Depends(get_db)):
    cfg = _ensure_defaults(db)
    rows = db.scalars(select(BackgroundAsset).order_by(BackgroundAsset.display_order.asc())).all()
    return {"settings": _cfg_dict(cfg), "items": [_bg_dict(r) for r in rows]}


@router.get("/api/v1/backgrounds/active")
def list_active_backgrounds(page: Optional[str] = None, db: Session = Depends(get_db)):
    cfg = _ensure_defaults(db)
    q = (
        select(BackgroundAsset)
        .where(BackgroundAsset.is_active.is_(True))
        .order_by(BackgroundAsset.display_order.asc())
        .limit(MAX_ACTIVE_BACKGROUNDS)
    )
    rows = db.scalars(q).all()
    if page:
        rows = [r for r in rows if r.assigned_page in ("all", page)]
    return {"settings": _cfg_dict(cfg), "items": [_bg_dict(r) for r in rows]}


@router.get("/api/v1/backgrounds/assets/{filename}")
def serve_background_asset(filename: str):
    safe_name = Path(filename).name
    target = (UPLOAD_DIR / safe_name).resolve()
    if not str(target).startswith(str(UPLOAD_DIR)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(target, headers={"Cache-Control": "public, max-age=86400"})


@router.post("/api/v1/admin/backgrounds", status_code=status.HTTP_201_CREATED)
async def create_background(
    display_name: str = Form(...),
    description: Optional[str] = Form(default=None),
    assigned_page: str = Form(default="all"),
    animation_type: str = Form(default="kenburns"),
    is_active: bool = Form(default=True),
    image_url: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    _ensure_defaults(db)

    if is_active:
        active_cnt = int(
            db.scalar(select(func.count()).select_from(BackgroundAsset).where(BackgroundAsset.is_active.is_(True))) or 0
        )
        if active_cnt >= MAX_ACTIVE_BACKGROUNDS:
            raise HTTPException(status_code=400, detail=f"Maximum {MAX_ACTIVE_BACKGROUNDS} active backgrounds allowed")

    asset_type = "image"
    final_url = image_url

    if file is not None:
        ext = Path(file.filename or "").suffix.lower()
        if ext not in ALLOWED_EXTS:
            raise HTTPException(status_code=400, detail=f"Unsupported file format '{ext}'")
        data = await file.read()
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds 10MB limit")
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"{uuid.uuid4().hex}{ext}"
        (UPLOAD_DIR / fname).write_bytes(data)
        final_url = f"/api/v1/backgrounds/assets/{fname}"
        if ext in (".mp4", ".webm"):
            asset_type = "video"
        elif ext == ".webp":
            asset_type = "webp"

    if not final_url:
        raise HTTPException(status_code=400, detail="Either file upload or image_url is required")

    max_order = int(db.scalar(select(func.coalesce(func.max(BackgroundAsset.display_order), -1))) or -1)
    rec = BackgroundAsset(
        image_url=final_url,
        asset_type=asset_type,
        display_name=display_name.strip(),
        description=description,
        display_order=max_order + 1,
        is_active=is_active,
        assigned_page=assigned_page,
        animation_type=animation_type,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return _bg_dict(rec)


@router.put("/api/v1/admin/backgrounds/reorder")
def reorder_backgrounds(
    payload: ReorderIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    for idx, bg_id in enumerate(payload.ids):
        rec = db.get(BackgroundAsset, bg_id)
        if rec:
            rec.display_order = idx
    db.commit()
    return {"reordered": len(payload.ids)}


@router.put("/api/v1/admin/backgrounds/settings")
def update_background_settings(
    payload: ConfigUpdateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    cfg = _ensure_defaults(db)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cfg, k, v)
    cfg.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(cfg)
    return _cfg_dict(cfg)


@router.put("/api/v1/admin/backgrounds/{background_id}")
def update_background(
    background_id: str,
    payload: BackgroundUpdateIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    rec = db.get(BackgroundAsset, background_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Background not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rec, k, v)
    db.commit()
    db.refresh(rec)
    return _bg_dict(rec)


@router.post("/api/v1/admin/backgrounds/{background_id}/toggle")
def toggle_background(
    background_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    rec = db.get(BackgroundAsset, background_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Background not found")
    if not rec.is_active:
        active_cnt = int(
            db.scalar(select(func.count()).select_from(BackgroundAsset).where(BackgroundAsset.is_active.is_(True))) or 0
        )
        if active_cnt >= MAX_ACTIVE_BACKGROUNDS:
            raise HTTPException(status_code=400, detail=f"Maximum {MAX_ACTIVE_BACKGROUNDS} active backgrounds allowed")
    rec.is_active = not rec.is_active
    db.commit()
    db.refresh(rec)
    return _bg_dict(rec)


@router.delete("/api/v1/admin/backgrounds/{background_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_background(
    background_id: str,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    require_min_role(ctx, "workspace_admin")
    rec = db.get(BackgroundAsset, background_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Background not found")
    db.delete(rec)
    db.commit()
    return None
