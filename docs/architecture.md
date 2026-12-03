# Architecture

AetherOps separates telemetry ingestion, asynchronous queueing, relational persistence, analytical aggregation, and real-time UI delivery:

```mermaid
flowchart LR
  Apps["AI Applications (OpenAI / Anthropic / Gemini / RAG / Agents)"] --> SDK["Python / JS SDKs"]
  SDK --> GW["Go Ingestion Gateway (:8090)"]
  GW --> API["FastAPI Control Plane (:8000)"]
  API --> Redact["Auth, Rate Limit & PII Redaction"]
  Redact --> Queue["Redis Queue & DLQ"]
  Queue --> Worker["Background Worker (app.worker)"]
  Worker --> DB["PostgreSQL 16 / SQLite"]
  Redact --> DB
  DB --> API
  API -->|"REST + SSE (/api/v1/notifications/stream)"| Web["React + Vite Dashboard (:5173)"]
  Worker -->|"SSRF-Protected Webhooks / Slack / Email"| Channels["Notification Channels"]
```

## Components
- **`web/`**: React 19 + Vite + Recharts white-theme enterprise dashboard.
- **`api/`**: Python 3.12 FastAPI backend with SQLAlchemy 2.0, Alembic migrations (`0001`–`0008`), JWT + RBAC, SQL-level aggregations, evaluation engine, and AI Operations Analyst.
- **`ingest/`**: Go 1.22 HTTP gateway (`POST /v1/telemetry`, `POST /v1/telemetry/batch`) with rate limiting and retry/backoff.
- **`sdk/`**: Lightweight Python and ESM JavaScript SDKs.
- **`deploy/`**: Nginx reverse proxy and PostgreSQL backup/restore scripts.
