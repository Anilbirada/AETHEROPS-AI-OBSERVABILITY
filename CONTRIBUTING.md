# Contributing to AetherOps

Thank you for contributing to **AetherOps**!

## Development Workflow
1. Fork the repository and create a feature branch (`git checkout -b feat/your-feature`).
2. Follow the setup instructions in [docs/installation.md](docs/installation.md).
3. Run all automated tests before opening a pull request:
   - Backend: `cd api && python -m pytest -v`
   - Frontend: `cd web && npm run build`
   - Go Gateway: `cd ingest && go vet ./... && go test ./...`
4. Keep commits clear and scoped (e.g., `feat:`, `fix:`, `docs:`, `test:`).
5. Never commit `.env` files, API keys, database files (`*.db`), or PII.
