# Deployment Guide

## Option 1: Docker Compose (Recommended for Self-Hosted / VPS)
1. Copy `.env.example` to `.env` and set strong `POSTGRES_PASSWORD` and `JWT_SECRET`.
2. Start all services (`db`, `redis`, `api`, `worker`, `ingest`, `web`, `nginx`):
   ```bash
   docker compose up --build -d
   ```
3. Access the unified Nginx ingress on `http://localhost` (or port `443` with TLS termination).
4. Backup & Restore PostgreSQL:
   ```bash
   ./deploy/backup_postgres.sh backup.sql
   ./deploy/restore_postgres.sh backup.sql
   ```

## Option 2: Render Blueprint (`render.yaml`)
1. Push this repository to GitHub.
2. In Render Dashboard, select **New +** → **Blueprint** and connect the repository.
3. Render automatically provisions PostgreSQL (`aetherops-db`), Key Value Redis (`aetherops-redis`), FastAPI (`aetherops-api`), Background Worker (`aetherops-worker`), Go Gateway (`aetherops-ingest`), and the React Static Site (`aetherops-web`).
4. Set `VITE_API_URL` and `CORS_ORIGINS` to match your assigned Render URLs.
