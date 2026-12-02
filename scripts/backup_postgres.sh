#!/bin/sh
# Dump the docker-compose PostgreSQL database to ./backups/nova-<timestamp>.sql.gz
set -eu
mkdir -p backups
STAMP=$(date +%Y%m%d-%H%M%S)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "backups/nova-$STAMP.sql.gz"
echo "backups/nova-$STAMP.sql.gz"
