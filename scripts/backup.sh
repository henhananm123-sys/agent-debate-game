#!/usr/bin/env bash
# Back up the SQLite database from the running app container.
#
#   scripts/backup.sh                 # writes backups/debates-<UTC time>.db.gz
#   BACKUP_DIR=/var/backups/da KEEP_DAYS=30 scripts/backup.sh
#
# Run it from the folder that holds docker-compose.yml. Nightly run: see the cron entry the
# Ansible playbook installs (03:15 every night).
#
# It uses SQLite's online backup API, not a file copy: a plain copy of a database that is being
# written to can be corrupt. The copy is integrity-checked before it leaves the container.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/debates-$(date -u +%Y%m%dT%H%M%SZ).db"

docker compose exec -T app python -c '
import os, sqlite3, sys
src = sqlite3.connect(os.environ["DB_PATH"])
dst = sqlite3.connect("/tmp/backup.db")
src.backup(dst)
ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
count = dst.execute("SELECT count(*) FROM debates").fetchone()[0]
dst.close(); src.close()
if ok != "ok":
    sys.exit("integrity check failed: " + ok)
sys.stderr.write("backing up %d debates\n" % count)
with open("/tmp/backup.db", "rb") as f:
    sys.stdout.buffer.write(f.read())
os.remove("/tmp/backup.db")
' > "$out"

# a real SQLite file starts with this text; anything else means the copy failed
if [ "$(head -c 15 "$out")" != "SQLite format 3" ]; then
  echo "backup failed: $out is not a SQLite file" >&2
  rm -f "$out"
  exit 1
fi
gzip -f "$out"
echo "wrote $out.gz ($(wc -c < "$out.gz") bytes)"

# drop backups older than KEEP_DAYS days
find "$BACKUP_DIR" -maxdepth 1 -name 'debates-*.db.gz' -mtime "+$KEEP_DAYS" -print -delete | sed 's/^/removed old backup /'
