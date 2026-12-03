# Installation & Local Setup

## Prerequisites
- Python 3.11+
- Node.js 20+
- Go 1.22+ (optional for running `ingest/` outside Docker)
- Docker Desktop / Docker Engine + Compose (optional for full containerized stack)

## 1. Backend API (`api/`)
```bash
cd api
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

## 2. Frontend (`web/`)
```bash
cd web
npm install
npm run dev -- --host 0.0.0.0
```
Open `http://localhost:5173` and click **Load demo data** (or sign in with `admin@aetherops.ai` / `AetherOps@2026!` after seeding).

## 3. Go Ingestion Gateway (`ingest/`, optional)
```bash
cd ingest
API_BASE_URL=http://localhost:8000 go run .
```

## 4. Background Worker (`api/app/worker.py`, optional with Redis)
```bash
cd api
python -m app.worker
```
