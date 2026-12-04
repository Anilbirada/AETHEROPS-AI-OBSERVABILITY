import asyncio
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.models import analytics as _analytics_models  # noqa: F401
from app.models import auth as _auth_models  # noqa: F401
from app.models import backgrounds as _backgrounds_models  # noqa: F401
from app.models import evals as _evals_models  # noqa: F401
from app.models import incidents as _incidents_models  # noqa: F401
from app.models import insights as _insights_models  # noqa: F401
from app.models import qe as _qe_models  # noqa: F401
from app.models import telemetry as _telemetry_models  # noqa: F401
from app.models.auth import Workspace
from app.routes import (
    admin,
    alerts,
    analytics,
    api_keys,
    auth,
    backgrounds,
    costs,
    demo,
    evaluations,
    events,
    health,
    incidents,
    insights,
    models_analytics,
    notifications,
    orgs,
    qe,
    services,
    traces,
)
from app.services.detection import run_intelligent_detection

settings = get_settings()


async def _background_detection_loop():
    while True:
        await asyncio.sleep(15)
        try:
            db = SessionLocal()
            try:
                ws_ids = db.scalars(select(Workspace.id)).all()
                run_intelligent_detection(db, workspace_id=None)
                for ws_id in ws_ids:
                    run_intelligent_detection(db, workspace_id=ws_id)
            finally:
                db.close()
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("AUTO_CREATE_TABLES", "false").lower() in ("1", "true", "yes"):
        Base.metadata.create_all(engine)
    try:
        db = SessionLocal()
        try:
            ws = demo.ensure_demo_admin(db)
            if os.getenv("SEED_DEMO_ON_STARTUP", "false").lower() in ("1", "true", "yes") and not os.getenv("PYTEST_CURRENT_TEST"):
                demo.seed_demo_workspace_data(db, workspace_id=ws.id)
        finally:
            db.close()
    except Exception:
        pass
    bg_task = None
    if os.getenv("DISABLE_BG_DETECTOR", "false").lower() not in ("1", "true", "yes"):
        bg_task = asyncio.create_task(_background_detection_loop())
    try:
        yield
    finally:
        if bg_task:
            bg_task.cancel()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Telemetry, model operations, evaluations and incident intelligence.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(api_keys.router)
app.include_router(events.router)
app.include_router(traces.router)
app.include_router(models_analytics.router)
app.include_router(costs.router)
app.include_router(analytics.router)
app.include_router(alerts.router)
app.include_router(incidents.router)
app.include_router(notifications.router)
app.include_router(evaluations.router)
app.include_router(services.router)
app.include_router(admin.router)
app.include_router(backgrounds.router)
app.include_router(demo.router)
app.include_router(insights.router)
app.include_router(qe.router)
