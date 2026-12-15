#!/usr/bin/env bash
# Return a host to the image tag that was running before the last deploy.
#
#   scripts/rollback.sh user@host
#
# deploy.sh records the tag it replaces in .deploy/previous_tag on the host. This script reads
# it and deploys it again through deploy.sh, so a rollback gets the same pull, restart and
# health check as any deploy. Running it twice returns to where you started.
# Same environment variables as deploy.sh (REMOTE_DIR, SSH_PORT, SSH_OPTS).
set -euo pipefail

TARGET="${1:?usage: scripts/rollback.sh user@host}"
REMOTE_DIR="${REMOTE_DIR:-/opt/devils-advocate}"
SSH_PORT="${SSH_PORT:-22}"

# shellcheck disable=SC2086
previous="$(ssh -p "$SSH_PORT" -o BatchMode=yes ${SSH_OPTS:-} "$TARGET" "cat '$REMOTE_DIR/.deploy/previous_tag' 2>/dev/null" || true)"
if [ -z "$previous" ]; then
  echo "No previous tag recorded on $TARGET ($REMOTE_DIR/.deploy/previous_tag). Nothing to roll back to." >&2
  exit 1
fi

echo "==> rolling back $TARGET to $previous"
# TODO(member4-task3): replace the next two lines with one command: call deploy.sh with the target and the previous tag
echo "rollback.sh is not finished yet" >&2
exit 1
