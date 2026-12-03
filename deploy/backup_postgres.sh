#!/usr/bin/env sh
set -eu
BACKUP_FILE="${1:-aetherops_$(date +%Y%m%d_%H%M%S).sql}"
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-aether}" "${POSTGRES_DB:-aetherops}" > "$BACKUP_FILE"
echo "Backup written to $BACKUP_FILE"
