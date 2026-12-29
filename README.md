# Devil's Advocate

Type a decision you are about to make. An AI opponent argues against it for 3 rounds, you defend it, and a judge
scores your defense out of 40. Everything runs locally and costs nothing: no paid API, no API key.

## Run it

You need Docker with the compose plugin, about 5 GB of free RAM and 8 GB of free disk.

```bash
docker compose up
```

Open http://localhost:8000. The first start downloads the model (about 2 GB). Until it is ready, the page shows
"The model is loading" with the progress. Later starts take seconds.

This starts exactly five containers: `frontend` (nginx, the web page), `backend` (FastAPI, the rules, database queries
and AI prompts), `db` (PostgreSQL, the debates), `gateway` (the
queue in front of the AI) and `ollama` (the model).

```bash
docker compose down        # stop; history and the model are kept
docker compose down -v     # stop and delete history and the model
```

## Settings

Everything has a default, so `.env` is optional. To change something:

```bash
cp .env.example .env       # then edit; every setting is explained in the file
docker compose up -d
```

### Change the model

1. Pick a model from https://ollama.com/library, for example `qwen2.5:1.5b` (smaller, faster) or `llama3.1:8b`
   (better, needs about 8 GB).
2. In `.env`, set `LLM_MODEL=qwen2.5:1.5b`. For a bigger model also raise `OLLAMA_MEM_LIMIT`.
3. Run `docker compose up -d`. The backend downloads the model by itself.

To use another OpenAI-compatible provider, set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. Its `/models` endpoint
must list the model name you chose.

### Make it faster

By default the model gets 2 CPUs. On a bigger machine raise `OLLAMA_CPUS` **and** `OLLAMA_THREADS` together, to the
same whole number. See [docs/member2.md](docs/member2.md) for why they must match.

## Optional extras

Both are off by default.

| Extra | Adds | Start | Then open |
|---------|------|-------|-----------|
| HTTPS | Ports 80 and 443 on the frontend, automatic certificates | `docker compose -f docker-compose.yml -f compose.https.yml up -d` | `https://<DOMAIN>` (default `https://localhost`, with a browser warning) |
| Monitoring | Prometheus, Grafana, one dashboard, one alert | `docker compose --profile monitoring up -d` | http://localhost:3000, login `admin` / `admin` |

Use both: `docker compose -f docker-compose.yml -f compose.https.yml --profile monitoring up -d`. Change `GRAFANA_ADMIN_PASSWORD` in `.env`
before the first start of Grafana, and `DB_PASSWORD` before the first start of the database. On a server with HTTPS, also set `APP_BIND=127.0.0.1`.

## Team work

The app is finished. Each of the 4 members still writes 6 or 7 small pieces, marked `TODO(memberN-taskT)` in the code. Start with
[CONTRIBUTING.md](CONTRIBUTING.md), then open your guide. How everything works, with screens, diagrams and the API:
[docs/DESIGN.md](docs/DESIGN.md).

| Member | Area | Files with your tasks | Guide |
|--------|------|-----------------------|-------|
| 1 | Images | `Dockerfile`, `.dockerignore`, `Makefile`, `monitoring/prometheus/alerts.yml` | [docs/member1.md](docs/member1.md) |
| 2 | Compose and configuration | `docker-compose.yml`, `.env.example`, `monitoring/prometheus/prometheus.yml` | [docs/member2.md](docs/member2.md) |
| 3 | Pipeline | `.github/workflows/ci.yml`, `.github/workflows/release.yml`, `app/observability.py` | [docs/member3.md](docs/member3.md) |
| 4 | Deployment | `scripts/deploy.sh`, `scripts/rollback.sh`, `ansible/playbook.yml`, `frontend/nginx/`, `loadtest/` | [docs/member4.md](docs/member4.md) |

Monitoring has no owner: each member writes a piece of it. See [docs/monitoring.md](docs/monitoring.md).

Check your work with `python scripts/check.py m2-t1` (one task) or `python scripts/check.py m2` (one member). With `make`
installed, `make check-m2-t1` does the same; Windows does not have it. Every pull request shows the same checks.

| Branch | What it is |
|--------|------------|
| `main` | Runs, but the 25 pieces are missing |
| `solution` | Everything finished: the backup and the answer key |

On `main`, `docker compose up` works from the start. Until the tasks are merged, these do not: the
`monitoring` profile (member 2, task 5), HTTPS with your own domain (member 4, task 5), keeping the history after
`docker compose down` (member 2, task 2), and deploying (members 1 and 4).

## How it works

```
browser --> frontend (nginx, web page) --> backend (FastAPI) --> gateway (queue) --> ollama (OpenAI-compatible API)
                                              |
                                           db (PostgreSQL) --> data on a volume
```

| Step | Request |
|------|---------|
| Start | `POST /api/debates` with `decision` (max 500 characters) and `persona` (`investor`, `parent`, `lawyer`) |
| Objection, 3 times | `POST /api/debates/{id}/objection`, streamed token by token |
| Reply, 3 times | `POST /api/debates/{id}/reply` with `text` (max 1000 characters) |
| Verdict | `POST /api/debates/{id}/verdict` returns the JSON scorecard |
| History | `GET /api/history`, `GET /api/leaderboard` |
| Health | `GET /health`, with `model_ready` |

- **Judge.** The reply is checked against the required shape. If it is malformed, the judge is asked once more. The
  total is always recomputed from the four scores, because small models add wrong.
- **Safety.** Decisions about self-harm, harming someone or stopping medical treatment are not debated; the user sees
  a short supportive message and nothing is stored. A keyword screen runs first, then one YES/NO question to the model.
  Replies go through the keyword screen only. Neither layer is perfect.
- **No accounts.** The history and leaderboard are visible to everyone who can open the app.

## Develop

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check . && pytest                         # the LLM is mocked

python scripts/play_debate.py                  # plays one full debate against the running stack and checks the JSON
```

To run only the backend without Docker, with a SQLite file in place of PostgreSQL and without the gateway, set `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL` and `DB_PATH=data/debates.db`,
then `python -m app.server`.
