#!/usr/bin/env bash
# Back up the PostgreSQL database from the running db container.
#
#   scripts/backup.sh                 # writes backups/debates-<UTC time>.sql.gz
#   BACKUP_DIR=/var/backups/da KEEP_DAYS=30 scripts/backup.sh
#
# Run it from the folder that holds docker-compose.yml. Nightly run: see the cron entry the
# Ansible playbook installs (03:15 every night).
#
# It uses pg_dump, not a copy of the files: the files of a running database change all the time, so
# a plain copy can be corrupt. pg_dump sees everything as it was at one moment, while the app runs.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/debates-$(date -u +%Y%m%dT%H%M%SZ).sql"

# --clean: the backup first removes the old tables, so restoring replaces them
docker compose exec -T db pg_dump -U debates -d debates --clean --if-exists --no-owner > "$out" \
  || { echo "backup failed: pg_dump stopped with an error" >&2; rm -f "$out"; exit 1; }

# pg_dump writes this line last; without it the backup was cut off
if ! tail -n 20 "$out" | grep -q "PostgreSQL database dump complete"; then
  echo "backup failed: $out is not complete" >&2
  rm -f "$out"
  exit 1
fi
gzip -f "$out"
echo "wrote $out.gz ($(wc -c < "$out.gz") bytes)"

# drop backups older than KEEP_DAYS days
find "$BACKUP_DIR" -maxdepth 1 -name 'debates-*.sql.gz' -mtime "+$KEEP_DAYS" -print -delete | sed 's/^/removed old backup /'
