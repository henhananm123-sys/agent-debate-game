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

This starts exactly two containers: `app` (FastAPI, SQLite, the web page) and `ollama` (the model).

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
3. Run `docker compose up -d`. The app downloads the model by itself.

To use another OpenAI-compatible provider, set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`. Its `/models` endpoint
must list the model name you chose.

### Make it faster

By default the model gets 2 CPUs. On a bigger machine raise `OLLAMA_CPUS` **and** `OLLAMA_THREADS` together, to the
same whole number. See [docs/member2.md](docs/member2.md) for why they must match.

## Optional profiles

Both are off by default.

| Profile | Adds | Start | Then open |
|---------|------|-------|-----------|
| `proxy` | Caddy, HTTPS with automatic certificates | `docker compose --profile proxy up -d` | `https://<DOMAIN>` (default `https://localhost`, with a browser warning) |
| `monitoring` | Prometheus, Grafana, one dashboard, one alert | `docker compose --profile monitoring up -d` | http://localhost:3000, login `admin` / `admin` |

Use both: `docker compose --profile proxy --profile monitoring up -d`. Change `GRAFANA_ADMIN_PASSWORD` in `.env`
before the first start of Grafana. On a server with the proxy, also set `APP_BIND=127.0.0.1` and `TRUST_PROXY=true`.

## Who owns what

| Member | Area | Branch | Main files | Guide |
|--------|------|--------|------------|-------|
| 1 | Images | `member1-images` | `Dockerfile`, `.dockerignore`, `Makefile` | [docs/member1.md](docs/member1.md) |
| 2 | Compose and configuration | `member2-compose` | `docker-compose.yml`, `.env.example`, `app/config.py` | [docs/member2.md](docs/member2.md) |
| 3 | Pipeline | `member3-pipeline` | `.github/workflows/`, `scripts/smoke.sh`, `scripts/scan.sh` | [docs/member3.md](docs/member3.md) |
| 4 | Deployment | `member4-deploy` | `scripts/deploy.sh`, `rollback.sh`, `backup.sh`, `restore.sh`, `ansible/`, `deploy/Caddyfile` | [docs/member4.md](docs/member4.md) |
| 5 | Monitoring and reliability | `member5-monitoring` | `app/observability.py`, `monitoring/`, `loadtest/` | [docs/member5.md](docs/member5.md) |

Each guide explains what was built and why, how to demonstrate it, five likely teacher questions with answers, and
a checklist to do by hand before merging.

**Merge order:** 1, then 2, then 3, 4 and 5 in any order. Branch 2 is built on 1, and branches 3, 4 and 5 are built on
2, because compose needs the Dockerfile and the rest needs compose. Use a merge commit, not squash, or the later
branches will show conflicts.

## How it works

```
browser --> app (FastAPI) --> ollama (OpenAI-compatible API)
               |
            SQLite file on a volume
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

To run the app without Docker, set `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL` and `DB_PATH=data/debates.db`,
then `python -m app.server`.
