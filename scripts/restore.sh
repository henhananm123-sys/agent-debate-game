#!/usr/bin/env bash
# Restore the PostgreSQL database from a backup made by backup.sh.
#
#   scripts/restore.sh backups/debates-20261222T031500Z.sql.gz --yes
#
# Run it from the folder that holds docker-compose.yml. It replaces the current database, so it
# asks for --yes. The data it replaces is saved first, as a normal backup.
# Steps: check the backup, stop the backend, save the current data, load the backup, start the backend.
set -euo pipefail

FILE="${1:?usage: scripts/restore.sh BACKUP.sql.gz --yes}"
[ "${2:-}" = "--yes" ] || { echo "This replaces the current database. Run again with --yes to confirm." >&2; exit 2; }
[ -f "$FILE" ] || { echo "no such file: $FILE" >&2; exit 1; }
FILE="$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"
cd "$(dirname "$0")/.."

gzip -t "$FILE" || { echo "backup file is damaged: $FILE" >&2; exit 1; }
gunzip -c "$FILE" | tail -n 20 | grep -q "PostgreSQL database dump complete" \
  || { echo "not a complete backup made by backup.sh, nothing was changed: $FILE" >&2; exit 1; }

echo "==> stopping backend"
docker compose stop backend
trap 'docker compose start backend' EXIT     # whatever happens, the backend comes back

echo "==> saving the current data first"
scripts/backup.sh

echo "==> restoring $FILE"
# --single-transaction: all of the backup is loaded, or nothing changes
gunzip -c "$FILE" | docker compose exec -T db \
  psql -U debates -d debates --quiet --single-transaction -v ON_ERROR_STOP=1 >/dev/null \
  || { echo "restore failed, the database is unchanged" >&2; exit 1; }
count="$(docker compose exec -T db psql -U debates -d debates -tAc 'SELECT count(*) FROM debates')"
echo "restored $count debates"

echo "==> starting backend"
trap - EXIT
docker compose start backend
for _ in $(seq 1 40); do
  id="$(docker compose ps -q backend)"
  if [ "$(docker inspect --format '{{.State.Health.Status}}' "$id" 2>/dev/null)" = "healthy" ]; then
    echo "OK: backend is healthy on the restored database"
    exit 0
  fi
  sleep 3
done
echo "backend did not become healthy after the restore" >&2
exit 1
