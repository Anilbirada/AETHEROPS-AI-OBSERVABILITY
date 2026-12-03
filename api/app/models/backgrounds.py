import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class BackgroundAsset(Base):
    __tablename__ = "background_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    image_url: Mapped[str] = mapped_column(String(500))
    asset_type: Mapped[str] = mapped_column(String(24), default="image")  # image | webp | video
    display_name: Mapped[str] = mapped_column(String(160))
    description: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    assigned_page: Mapped[str] = mapped_column(String(60), default="all")
    animation_type: Mapped[str] = mapped_column(String(32), default="kenburns")
    transition_duration_ms: Mapped[int] = mapped_column(Integer, default=2000)
    overlay_opacity: Mapped[float] = mapped_column(Float, default=0.68)
    blur_px: Mapped[int] = mapped_column(Integer, default=18)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class BackgroundConfig(Base):
    __tablename__ = "background_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    slideshow_duration_ms: Mapped[int] = mapped_column(Integer, default=10000)
    transition_speed_ms: Mapped[int] = mapped_column(Integer, default=2000)
    overlay_opacity: Mapped[float] = mapped_column(Float, default=0.68)
    blur_intensity_px: Mapped[int] = mapped_column(Integer, default=18)
    animations_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
