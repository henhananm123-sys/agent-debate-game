# Load test results

**One host with the default settings handles 2 simultaneous debates.** "Handles" means: no errors, and 95% of
objections are complete within 30 seconds. Up to 8 at once also finished without errors, but people wait too long.

The limit is the model, not the app. With a fake model that answers at a fixed speed, the same app container handled
100 simultaneous debates.

## With the real model

Date: 2026-12-15. Host: laptop, Intel Core i5-12500H (16 threads), 16 GB RAM, Docker Desktop on Windows with 8 GB.
Stack: defaults (`llama3.2:3b`, ollama limited to 2 CPUs and 4 GB, app 1 CPU and 256 MB, `OLLAMA_NUM_PARALLEL=1`),
with the monitoring profile on. Only `RATE_LIMIT_PER_MINUTE` was raised, because k6 uses a single IP address.

| Simultaneous debates | Objection, median | Objection, p95 | Verdict, average | Whole debate, average | Errors | Within the limit? |
|---|---|---|---|---|---|---|
| 1 | 9.1 s | 9.4 s | 31 s | 57 s | 0 | yes |
| **2** | 15.4 s | 19.8 s | 48 s | 91 s | 0 | **yes** |
| 4 | 27.9 s | 43.9 s | 88 s | 169 s | 0 | no |
| 8 | 52.3 s | 76.4 s | 155 s | 301 s | 0 | no |

How to read it:

- Throughput stays at about 1.1 debates per minute however many run at once. Ollama answers one request at a time and
  the rest queue, so more users means a longer wait, not more debates.
- The virtual users reply instantly. Real people read and type between rounds, which leaves the model free for others,
  so a real host should serve somewhat more than 2 people. That was not measured; try `-e THINK_SECONDS=30`.
- Times include waiting in the queue and run to the last word. The first words appear earlier.
- Each row is one run with one debate per user. Treat the numbers as a guide, not as exact.

## With a mocked model (the app alone)

Fake model: 100 ms per word, about 3 s per objection, any number at once. Three debates per user.

| Simultaneous debates | Objection, p95 | Failed requests | Debates completed |
|---|---|---|---|
| 50 | 3.7 s | 0% | 150 of 150 |
| **100** | 6.0 s | 0% | 300 of 300 |
| 200 | 58.1 s | 6.3% | 302 of 600 |

At 200 the app starts failing. The likely cause is the HTTP client's default limit of 100 connections to the model
server; this was not confirmed. It does not matter until the model is about 50 times faster.

## How to handle more

In order of effect: run Ollama on a GPU; give it more CPUs (raise `OLLAMA_CPUS` and `OLLAMA_THREADS` together); use a
smaller model; point `LLM_BASE_URL` at a bigger server. Measure again after each change.

## Run it again

```bash
# real model: set RATE_LIMIT_PER_MINUTE=100000 in .env first, and put it back to 60 afterwards
docker compose up -d
docker run --rm -i --network devils-advocate_private -e BASE_URL=http://app:8000 -e VUS=2 \
  grafana/k6:2.4.0 run - < loadtest/debate.js

# mocked model (compose.smoke.yml comes from Member 3's branch)
export RATE_LIMIT_PER_MINUTE=10000000 MOCK_TOKEN_DELAY_MS=100 MOCK_FIRST_JUDGE_MALFORMED=0 APP_PORT=18200
docker compose -p da-load -f docker-compose.yml -f compose.smoke.yml up -d --wait --build
docker run --rm -i --network da-load_private -e BASE_URL=http://app:8000 -e VUS=100 -e ITERATIONS=3 \
  grafana/k6:2.4.0 run - < loadtest/debate.js
docker compose -p da-load -f docker-compose.yml -f compose.smoke.yml down -v
```
