# API Documentation

Interactive Swagger/OpenAPI docs are available at `GET /docs` when the FastAPI server is running.

## Key Endpoints

### Health
- `GET /health` — API & database connectivity status.

### Authentication & Multi-Tenancy
- `POST /api/v1/auth/register` — Register user, auto-create organization & workspace, return JWT + refresh token.
- `POST /api/v1/auth/login` — Authenticate with email/password (+ optional `mfa_code`).
- `POST /api/v1/auth/refresh` — Rotate refresh token (with reuse detection).
- `GET /api/v1/auth/me` — Current user, organizations, workspaces, and memberships.
- `GET/POST /api/v1/orgs`, `GET/POST /api/v1/orgs/{org_id}/workspaces`, `GET/POST /api/v1/orgs/{org_id}/members`.
- `GET/POST /api/v1/workspaces/{workspace_id}/api-keys`, `POST .../rotate`, `DELETE .../{key_id}`.

### Telemetry & Traces
- `POST /api/v1/events`, `POST /api/v1/events/batch` — Sync ingest with `X-API-Key` & `idempotency_key` deduplication.
- `POST /api/v1/events/async`, `POST /api/v1/events/batch/async` — Redis queue async ingest.
- `GET /api/v1/traces`, `GET /api/v1/traces/{trace_id}`, `GET /api/v1/traces/compare`, `GET /api/v1/traces/export?format=csv|json`.

### Analytics, Costs & AI Intelligence
- `GET /api/v1/overview`, `GET /api/v1/breakdown`, `GET /api/v1/models/analytics`, `GET/POST /api/v1/models/pricing`.
- `GET /api/v1/costs/summary`, `GET/PUT /api/v1/costs/budget`.
- `POST /api/v1/ai/insights`, `GET /api/v1/ai/insights/history`, `GET /api/v1/ai/anomalies`, `POST /api/v1/ai/ask`, `GET /api/v1/ai/compliance`.

### Alerts, Incidents, Notifications & Evaluations
- `GET/POST /api/v1/alerts`, `PATCH/DELETE /api/v1/alerts/{rule_id}`, `POST /api/v1/alerts/detect`, `POST /api/v1/alerts/test`.
- `GET /api/v1/incidents`, `POST /api/v1/incidents/{id}/{acknowledge|assign|investigate|resolve|reopen|comments|explain}`.
- `GET /api/v1/notifications/stream` (SSE), `GET /api/v1/notifications/in-app`, `GET/POST/DELETE /api/v1/notifications/channels`.
- `GET /api/v1/evaluations`, `GET/POST /api/v1/evaluations/datasets`, `POST .../cases`, `GET/POST /api/v1/evaluations/suites`, `POST .../run`.
