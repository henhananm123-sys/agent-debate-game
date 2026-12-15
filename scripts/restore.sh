#!/usr/bin/env bash
# Restore the SQLite database from a backup made by backup.sh.
#
#   scripts/restore.sh backups/debates-20261215T031500Z.db.gz --yes
#
# Run it from the folder that holds docker-compose.yml. It replaces the current database, so it
# asks for --yes. The database it replaces is kept in the volume as debates.db.before-restore.
# Steps: check the backup, stop the app, swap the file, start the app, wait for healthy.
set -euo pipefail

FILE="${1:?usage: scripts/restore.sh BACKUP.db.gz --yes}"
[ "${2:-}" = "--yes" ] || { echo "This replaces the current database. Run again with --yes to confirm." >&2; exit 2; }
[ -f "$FILE" ] || { echo "no such file: $FILE" >&2; exit 1; }
FILE="$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"
cd "$(dirname "$0")/.."

gzip -t "$FILE" || { echo "backup file is damaged: $FILE" >&2; exit 1; }

echo "==> stopping app"
docker compose stop app

echo "==> restoring $FILE"
gunzip -c "$FILE" | docker compose run --rm --no-deps -T app python -c '
import os, sqlite3, sys
path = os.environ["DB_PATH"]
new = path + ".restore"
data = sys.stdin.buffer.read()
if not data.startswith(b"SQLite format 3"):
    sys.exit("not a SQLite file, nothing was changed")
with open(new, "wb") as f:
    f.write(data)
db = sqlite3.connect(new)
ok = db.execute("PRAGMA integrity_check").fetchone()[0]
count = db.execute("SELECT count(*) FROM debates").fetchone()[0]
db.close()
if ok != "ok":
    os.remove(new)
    sys.exit("integrity check failed, nothing was changed: " + ok)
if os.path.exists(path):
    os.replace(path, path + ".before-restore")
for leftover in (path + "-wal", path + "-shm"):   # belong to the old database
    if os.path.exists(leftover):
        os.remove(leftover)
os.replace(new, path)
print("restored %d debates" % count)
' || { echo "restore failed, starting the app with the database it had" >&2; docker compose start app; exit 1; }

echo "==> starting app"
docker compose start app
for _ in $(seq 1 40); do
  id="$(docker compose ps -q app)"
  if [ "$(docker inspect --format '{{.State.Health.Status}}' "$id" 2>/dev/null)" = "healthy" ]; then
    echo "OK: app is healthy on the restored database"
    exit 0
  fi
  sleep 3
done
echo "app did not become healthy after the restore" >&2
exit 1
