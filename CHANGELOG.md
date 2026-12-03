# Changelog

## v1.3.0 (2026-12-03)
- Modularized FastAPI backend (`core/`, `models/`, `schemas/`, `services/`, `routes/`) with Alembic migrations (`0001`–`0008`).
- Added JWT authentication, refresh-token rotation, TOTP MFA, Google OAuth adapter, 6-tier RBAC, and strict multi-tenant workspace isolation.
- Added Redis async ingestion queue, DLQ + replay, sliding-window rate limiting, Go batch ingestion gateway, and Python/JS SDKs.
- Added Trace Explorer, multi-span timelines, CSV/JSON export, versioned `ModelPricing`, and Workspace Budgets.
- Added AI Operations Analyst, Aether Copilot (`/api/v1/ai/ask`), Compliance (PII) tracking, and real-time SSE alert pop-ups.
- Added real Evaluation Engine (`EvalDataset`, `EvalTestCase`, `EvalSuite`, `EvalRun`, `EvalCaseResult`) and Service Monitoring.
- Redesigned React + Vite frontend into a responsive white-theme multicolor-gradient enterprise SaaS UI.
- Added Docker Compose production stack (`nginx`, `web`, `api`, `worker`, `ingest`, `redis`, `db`) and Render Blueprint (`render.yaml`).
