#!/usr/bin/env bash
# Deploy an image tag to a Linux host over SSH.
#
#   scripts/deploy.sh user@host TAG
#   APP_IMAGE=ghcr.io/owner/devils-advocate scripts/deploy.sh deploy@203.0.113.10 3f2c1ab...
#
# What it does: copies the compose file and its config to the host, sets APP_TAG in the host's
# .env, pulls both images (backend, frontend), restarts them, and waits until both are healthy. If not
# become healthy, the previous tag is put back automatically and the script exits 1.
#
# Environment: APP_IMAGE   image name without tag (default: keep what the host's .env says)
#              REMOTE_DIR  install folder on the host (default /opt/devils-advocate)
#              SSH_PORT    (default 22)      SSH_OPTS  extra ssh options
#              HEALTH_TIMEOUT seconds to wait for healthy (default 120)
set -euo pipefail

# TODO(member4-task1): set TARGET to argument 1 and TAG to argument 2, and stop with a usage message if one is missing
TARGET=""
TAG=""
REMOTE_DIR="${REMOTE_DIR:-/opt/devils-advocate}"
SSH_PORT="${SSH_PORT:-22}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-120}"
APP_IMAGE="${APP_IMAGE:-}"
cd "$(dirname "$0")/.."

case "$TAG" in *[!A-Za-z0-9._-]*) echo "invalid tag: $TAG" >&2; exit 2 ;; esac
case "$APP_IMAGE" in *[!A-Za-z0-9._:/-]*) echo "invalid image name: $APP_IMAGE" >&2; exit 2 ;; esac

# shellcheck disable=SC2086
remote() { ssh -p "$SSH_PORT" -o BatchMode=yes ${SSH_OPTS:-} "$TARGET" "$@"; }

echo "==> copying compose file and config to $TARGET:$REMOTE_DIR"
files="docker-compose.yml compose.https.yml .env.example scripts/backup.sh scripts/restore.sh"
[ -d monitoring ] && files="$files monitoring"
# shellcheck disable=SC2086
tar -czf - $files | remote "mkdir -p '$REMOTE_DIR' && tar -xzf - -C '$REMOTE_DIR'"

echo "==> deploying tag $TAG"
remote "bash -s -- '$REMOTE_DIR' '$TAG' '$APP_IMAGE' '$HEALTH_TIMEOUT'" <<'REMOTE'
set -euo pipefail
dir="$1"; tag="$2"; image="$3"; timeout="$4"
cd "$dir"
mkdir -p .deploy
[ -f .env ] || { cp .env.example .env; echo "created .env from .env.example"; }

set_env() {  # set_env KEY VALUE : replace the line in .env, or add it
  if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi
}
healthy() {
  for name in backend frontend; do
    id="$(docker compose ps -q "$name")"
    [ -n "$id" ] && [ "$(docker inspect --format '{{.State.Health.Status}}' "$id" 2>/dev/null)" = "healthy" ] || return 1
  done
}
wait_healthy() {
  end=$(( $(date +%s) + timeout ))
  until healthy; do
    [ "$(date +%s)" -lt "$end" ] || return 1
    sleep 3
  done
}
start() { docker compose up -d --no-build --remove-orphans; }

# the tag that last ran healthy here; empty on the first deploy
old_tag="$(cat .deploy/current_tag 2>/dev/null || true)"
old_image="$(grep '^APP_IMAGE=' .env | cut -d= -f2- || true)"
[ -n "$image" ] && set_env APP_IMAGE "$image"
set_env APP_TAG "$tag"

revert() {
  echo "!! $1: putting back tag '${old_tag:-none}'"
  [ -n "$old_image" ] && set_env APP_IMAGE "$old_image"
  [ -n "$old_tag" ] && set_env APP_TAG "$old_tag" && start && wait_healthy && echo "previous version is running again"
  exit 1
}

docker compose pull --quiet backend frontend || revert "could not pull the images"
start || revert "compose could not start the stack"
wait_healthy || { docker compose logs --no-color --tail 30 backend frontend || true; revert "not healthy after ${timeout}s"; }

if [ -n "$old_tag" ] && [ "$old_tag" != "$tag" ]; then echo "$old_tag" > .deploy/previous_tag; fi
echo "$tag" > .deploy/current_tag
echo "$(date -u +%FT%TZ) deployed $tag (was ${old_tag:-none})" >> .deploy/history.log
echo "OK: $(docker inspect --format '{{.Config.Image}}' "$(docker compose ps -q backend)") and its frontend are healthy"
REMOTE
