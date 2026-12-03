# Testing Guide

## Backend Tests (Pytest)
```bash
cd api
pip install -r requirements.txt pytest
python -m pytest -v
```
Covers:
- `test_phase1.py`: Health, batch ingest, idempotency, PII redaction, SQL aggregations, alert CRUD, Alembic upgrade/downgrade.
- `test_phase2.py`: Auth, refresh-token rotation & reuse detection, TOTP MFA, RBAC, API key rotation, cross-tenant isolation.
- `test_phase3.py`: Redis queue worker, DLQ replay, backpressure (`503`), rate limiting (`429`), Python SDK.
- `test_phase4.py`: Trace timeline/compare/export, privacy masking, versioned pricing immutability, budgets.
- `test_phase5.py`: Anomaly detection, structured AI insights, history isolation.
- `test_phase6.py`: SSRF protection, alert evaluation, deduplication, incident lifecycle.
- `test_phase7.py`: Real evaluation dataset/suite execution, service health (`healthy`/`degraded`/`stale`).
- `test_realtime_alerts.py`: Real-time detection engine, in-app notification actions, snooze/mute/resolve.
- `test_backgrounds.py`: Background asset upload, max-10 limit, reorder, RBAC.
- `test_copilot.py`: Aether Copilot `/ai/ask`, Compliance (PII), seeded admin login.
- `test_e2e_flow.py`: Full end-to-end enterprise workflow.

## Frontend Build Check
```bash
cd web
npm install
npm run build
```

## Go Gateway Checks
```bash
cd ingest
go vet ./...
go build ./...
```
