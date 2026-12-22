# Load test results

**One host with the default settings handles 2 simultaneous debates.** "Handles" means: no errors, and 95% of
objections are complete within 30 seconds. At 4 nothing fails but people wait too long. At 8 some verdicts time out.

The limit is the model, not the app. With a fake model that answers at a fixed speed, the same app container handled
100 simultaneous debates.

## With the real model

Date: 2026-12-15. Host: laptop, Intel Core i5-12500H (16 threads), 16 GB RAM, Docker Desktop on Windows with 8 GB.
Stack: defaults (`llama3.2:3b`, ollama limited to 2 CPUs and 4 GB, app 1 CPU and 256 MB, `OLLAMA_NUM_PARALLEL=1`),
the finished version of everything.

| Simultaneous debates | Objection, median | Objection, p95 | Verdict, average | Whole debate, average | Failed requests | Within the limit? |
|---|---|---|---|---|---|---|
| 1 | 13.2 s | 27.1 s | 65 s | 117 s | 0 | yes |
| **2** | 20.3 s | 28.1 s | 94 s | 151 s | 0 | **yes, just** |
| 4 | 43.2 s | 52.3 s | 167 s | 281 s | 0 | no |
| 8 | 69.3 s | 90.9 s | 214 s | 369 s | 5 of 64 | no |

At 8, five verdicts failed with HTTP 502: they queued behind the others for longer than `LLM_TIMEOUT_SECONDS` (300).
The user can press "Try again", but this is the point where the host stops coping.

An earlier run the same day, before the judge prompt was improved (shorter verdicts), was faster: objection p95 of
9 s, 20 s, 44 s and 76 s for 1, 2, 4 and 8 users, with no failures. Both runs give the same answer: 2.

How to read it:

- Throughput stays near one debate per minute however many run at once. Ollama answers one request at a time and
  the rest queue, so more users means a longer wait, not more debates.
- The virtual users reply instantly. Real people read and type between rounds, which leaves the model free for others,
  so a real host should serve somewhat more than 2 people. That was not measured; try `-e THINK_SECONDS=30`.
- Times include waiting in the queue and run to the last word. The first words appear earlier.
- Each row is one run with one debate per user, and the two runs differ by up to a factor of 3 at one user. Treat
  the numbers as a guide, not as exact.

## With a mocked model (the app alone)

Fake model: 100 ms per word, about 3 s per objection, any number at once. Three debates per user.

| Simultaneous debates | Objection, p95 | Failed requests | Debates completed |
|---|---|---|---|
| 50 | 3.7 s | 0% | 150 of 150 |
| **100** | 6.0 s | 0% | 300 of 300 |
| 200 | 58.1 s | 6.3% | 302 of 600 |

At 200 the app starts failing. The likely cause is the HTTP client's default limit of 100 connections to the model
server; this was not confirmed. It does not matter until the model is about 50 times faster.

## Member 4's run

| What | Value |
|------|-------|
| Date | 2026-12-15 |
| Computer | Laptop, Intel Core i5-12500H, 16 GB RAM, Docker Desktop on Windows |
| Users (VUS) | 2 |
| Duration | 3m |
| Debates completed | 4 |
| Objection, p95 | 22.6 s |
| Checks passed | 100% (32 of 32) |

The same test a few minutes earlier, while other programs were using the laptop, finished only 2 debates with an
objection p95 of 65.8 s. So "2 simultaneous debates" holds for a computer that does nothing else.

## How to handle more

In order of effect: run Ollama on a GPU; give it more CPUs (raise `OLLAMA_CPUS` and `OLLAMA_THREADS` together); use a
smaller model; point `LLM_BASE_URL` at a bigger server. Measure again after each change.

## Again with PostgreSQL and the AI gateway

Date: 2026-12-22, same laptop, 2 simultaneous debates for 3 minutes: 4 debates completed, objection p95 18.0 s, 32 of
32 checks passed. So the two new services do not make it slower, and the answer stays 2. The bigger table above was
measured before the change and not repeated.

After the split into frontend and backend, with the fake model and 100 simultaneous debates for 1 minute, two runs:
objection p95 6.2 s with 18 of 2642 calls failed (Prometheus and Grafana were starting on the same laptop), then 0 of
3200 failed. The cause of the 18 was not found. The real model was not measured again after the split.

## Run it again

```bash
# real model. Above 8 users set RATE_LIMIT_PER_MINUTE=100000 in .env first: k6 uses one IP address
docker compose up -d
docker run --rm -i --network container:devils-advocate-frontend-1 -e VUS=2 -e DURATION=3m \
  grafana/k6:2.4.0 run - < loadtest/debate.js

# mocked model
export RATE_LIMIT_PER_MINUTE=10000000 MOCK_TOKEN_DELAY_MS=100 MOCK_FIRST_JUDGE_MALFORMED=0 APP_PORT=18200
docker compose -p da-load -f docker-compose.yml -f compose.smoke.yml up -d --wait --build
docker run --rm -i --network container:da-load-frontend-1 -e VUS=100 -e DURATION=1m \
  grafana/k6:2.4.0 run - < loadtest/debate.js
docker compose -p da-load -f docker-compose.yml -f compose.smoke.yml down -v
```

The two big tables above were made with an earlier version of the script: a fixed number of debates per user (1 with
the real model, 3 with the mocked one) instead of a duration.
