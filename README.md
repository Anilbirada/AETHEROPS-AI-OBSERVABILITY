# AETHEROPS

**Monitor. Test. Validate. Analyze. Optimize.**

[![CI](https://github.com/Anilbirada/AETHEROPS-AI-OBSERVABILITY/actions/workflows/ci.yml/badge.svg)](https://github.com/Anilbirada/AETHEROPS-AI-OBSERVABILITY/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB.svg?logo=react&logoColor=black)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Go 1.22+](https://img.shields.io/badge/Go-1.22+-00ADD8.svg?logo=go&logoColor=white)](https://go.dev/)

AetherOps is an enterprise-grade **AI Testing, AI Validation, and AI Observability** platform built for engineering teams operating production LLM applications, autonomous agents, and multi-model AI pipelines.

---

## Overview

Modern AI systems fail silently through prompt drift, hallucinated tool calls, token cost spikes, latency regressions, and unvalidated model updates. **AetherOps** unifies end-to-end AI lifecycle telemetry into a single control plane:

- **AI Testing & Regression Gates** — Manage test suites, test cases, automated test runs, regression baselines, and concurrent load testing.
- **AI Evaluation & Quality Scoring** — Curate datasets, configure rule-based and LLM-judge evaluators, execute evaluation runs, and export structured reports.
- **Distributed Observability** — Inspect end-to-end traces, nested spans, structured logs, and multi-turn agent sessions.
- **AI Monitoring & Governance** — Track models, applications, autonomous AI agents, provider health, token expenditure, and budget utilization.
- **Intelligence & Operations** — Automated AI insights, anomaly detection, alert rules, incident workflows, Bayes AI Copilots, and workspace governance.

---

## Architecture

```mermaid
flowchart LR
    SDK["AI Apps / Agents / Python & TypeScript SDKs"] -->|OTLP / HTTP Traces| GW["Go Telemetry Gateway (:8080)"]
    SDK -->|Direct API / Evaluations| API["FastAPI Control Plane (:8000)"]
    GW -->|Stream / Queue| REDIS[("Redis / Worker Queue")]
    GW -->|Persist Telemetry| DB[("PostgreSQL + SQLAlchemy")]
    REDIS -->|Async Jobs| WORKER["Python Worker (Evaluations & Anomaly Detection)"]
    WORKER --> DB
    API <--> DB
    API <--> REDIS
    WEB["React + Vite Enterprise UI (:5173)"] <-->|REST + JWT / OAuth2| API
    NGINX["Nginx Reverse Proxy"] --> WEB
    NGINX --> API
    NGINX --> GW
```

See [docs/architecture.md](docs/architecture.md) for detailed component responsibilities and data flow.

---

## Repository Structure

```text
ai-observability-platform/
├── .github/
│   └── workflows/
│       └── ci.yml              # GitHub Actions CI (Pytest, Alembic, Vite build, Go checks)
├── api/                        # FastAPI backend, SQLAlchemy models, Alembic migrations, Pytest suite
│   ├── alembic/
│   ├── app/
│   │   ├── routers/
│   │   ├── services/
│   │   └── main.py
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── docs/                       # Architecture, installation, API, configuration, testing & deployment guides
├── ingest/                     # High-throughput Go telemetry ingestion gateway
│   ├── main.go
│   ├── go.mod
│   └── Dockerfile
├── infra/                      # Nginx & infrastructure configuration
├── sdk/                        # Python & TypeScript instrumentation SDKs
├── web/                        # React 19 + Vite + TypeScript enterprise frontend
│   ├── src/
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml          # Full multi-service stack (db, redis, api, worker, ingest, web, nginx)
├── render.yaml                 # Render Blueprint deployment definition
├── .env.example                # Safe environment variable template
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
└── SECURITY.md
```

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons |
| **Backend API** | Python 3.11+, FastAPI, SQLAlchemy, Alembic, Pydantic, PyJWT |
| **Telemetry Gateway** | Go 1.22+ (`ingest/`), high-concurrency OTLP/HTTP ingestion |
| **Data & Queue** | PostgreSQL (SQLite supported for local dev), Redis, Background Worker |
| **Infrastructure** | Docker, Docker Compose, Nginx, Render Blueprint (`render.yaml`), GitHub Actions |

---

## Quick Start

### 1. Clone & Configure Environment

```bash
git clone https://github.com/Anilbirada/AETHEROPS-AI-OBSERVABILITY.git
cd AETHEROPS-AI-OBSERVABILITY
cp .env.example .env
```

Update `.env` with your local credentials (never commit `.env`).

### 2. Run with Docker Compose (Recommended)

```bash
docker compose up --build
```

- **Frontend UI:** `http://localhost:5173` (or `http://localhost:80` via Nginx)
- **FastAPI Docs:** `http://localhost:8000/docs`
- **Go Ingest Gateway:** `http://localhost:8080/healthz`

### 3. Local Development (Without Docker)

**Backend (`api/`):**

```bash
cd api
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

**Frontend (`web/`):**

```bash
cd web
npm install
npm run dev
```

For full setup instructions, see [docs/installation.md](docs/installation.md) and [docs/configuration.md](docs/configuration.md).

---

## Testing

Run the backend test suite and frontend production build:

```bash
# Backend unit & integration tests
cd api
pytest -v

# Frontend TypeScript / Vite build check
cd ../web
npm run build
```

See [docs/testing.md](docs/testing.md) for test coverage details and CI pipeline checks.

---

## Documentation

- [Architecture Overview](docs/architecture.md)
- [Installation Guide](docs/installation.md)
- [Configuration Reference](docs/configuration.md)
- [API Documentation](docs/api-documentation.md)
- [Testing Guide](docs/testing.md)
- [Deployment Guide (Docker & Render)](docs/deployment.md)

---

## Contributing & Security

- Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.
- Report security vulnerabilities responsibly as outlined in [SECURITY.md](SECURITY.md).
- Release history is tracked in [CHANGELOG.md](CHANGELOG.md).

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
