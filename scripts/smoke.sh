#!/usr/bin/env bash
# Smoke test: start the stack with compose (LLM mocked), call /health, play one debate, tear down.
# Uses its own project name and port, so it never touches a stack you already have running.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${SMOKE_PORT:-18000}"
PYTHON="${PYTHON:-python3}"
export APP_PORT="$PORT" APP_BIND=127.0.0.1 LLM_MODEL=mock RATE_LIMIT_PER_MINUTE=1000
compose() { docker compose -p da-smoke -f docker-compose.yml -f compose.smoke.yml "$@"; }

cleanup() {
  code=$?
  if [ "$code" -ne 0 ]; then
    echo "--- smoke test FAILED, last container logs ---"
    compose logs --no-color --tail 60 || true
  fi
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  exit "$code"
}
trap cleanup EXIT

echo "== start stack =="
compose up -d --build --wait --wait-timeout 180
test "$(compose ps -q | wc -l)" -eq 5 || { echo "expected exactly 5 containers"; exit 1; }

echo "== /health =="
# The retry matters only while the image has no HEALTHCHECK: then --wait returns before the backend listens.
curl -fsS --retry 30 --retry-delay 1 --retry-all-errors "http://127.0.0.1:$PORT/health"; echo

echo "== the frontend serves the page, and keeps /metrics private =="
curl -fsS "http://127.0.0.1:$PORT/" | grep -q "/static/app.js" || { echo "the web page is missing"; exit 1; }
curl -fsS -o /dev/null "http://127.0.0.1:$PORT/static/app.js"
code="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/metrics")"
test "$code" = 404 || { echo "/metrics is open to everybody (HTTP $code)"; exit 1; }

echo "== one full debate =="
"$PYTHON" scripts/play_debate.py --base-url "http://127.0.0.1:$PORT" --wait 60

echo "== judge retry really happened (mock sent bad JSON first) =="
compose exec -T ollama python -c "
import json, urllib.request
s = json.load(urllib.request.urlopen('http://127.0.0.1:11434/stats'))
assert s['judge_calls'] == 2, s
print('judge was called twice:', s)"

echo "== the debate is in PostgreSQL, and the questions went through the gateway =="
saved="$(compose exec -T db psql -U debates -d debates -tAc "SELECT count(*) FROM debates WHERE status='done'")"
test "$saved" -eq 1 || { echo "expected 1 finished debate in the database, found $saved"; exit 1; }
asked="$(compose logs --no-log-prefix gateway | grep -c '"path": "/v1/chat/completions", "status": 200')"
test "$asked" -ge 6 || { echo "expected at least 6 questions in the gateway log, found $asked"; exit 1; }
echo "1 debate saved, $asked questions answered through the gateway"
echo "SMOKE TEST PASSED"
