# Configuration

Copy `.env.example` to `.env` and configure the variables below.

| Variable | Description | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL or SQLite connection URL | `sqlite:///./observability.db` |
| `REDIS_URL` | Redis URL for async ingestion queue & DLQ | `""` (sync fallback) |
| `JWT_SECRET` | Secret key for signing JWT access tokens | dev placeholder (change in prod) |
| `AUTH_REQUIRED` | Require JWT/API key on all protected routes | `false` |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173` |
| `REDACT_PII` | Automatically redact PII & secrets on ingest | `true` |
| `RATE_LIMIT_PER_MINUTE` | Max ingest requests per API key / IP per minute | `600` |
| `AI_BASE_URL` | Optional OpenAI/Anthropic-compatible base URL | `""` (local diagnostics) |
| `AI_API_KEY` | API key for external AI diagnostics provider | `""` |
| `AI_MODEL` | Model name for AI diagnostics | `gpt-4o-mini` |
| `GOOGLE_CLIENT_ID` | Optional Google OAuth client ID | `""` |
| `GOOGLE_CLIENT_SECRET` | Optional Google OAuth client secret | `""` |
| `VITE_API_URL` | Backend API base URL for Vite frontend | `http://localhost:8000` |
