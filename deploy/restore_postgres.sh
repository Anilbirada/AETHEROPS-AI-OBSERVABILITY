#!/usr/bin/env sh
set -eu
BACKUP_FILE="${1:?Usage: restore_postgres.sh <backup.sql>}"
docker compose exec -T db psql -U "${POSTGRES_USER:-aether}" -d "${POSTGRES_DB:-aetherops}" < "$BACKUP_FILE"
echo "Restored database from $BACKUP_FILE"
