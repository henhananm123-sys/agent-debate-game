# Member 5: Monitoring and reliability

You own how the team knows that the app works, and how many people it can serve.

The project is finished except for 5 small pieces that you write yourself. Each one is marked in the code with
`TODO(member5-taskT)`. Work in your own branch `member5-tasks`; the exact git steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

For each task: read it, change the file, **delete the TODO comment**, run the check, commit.

Tasks 4 and 5 need Docker running. Task 5 needs the real model, so do it when your computer is not busy.

| Task | What | File and line | Time | Check |
|---|---|---|---|---|
| 1 | Request ID in the logs | `app/observability.py` 52 | 5 min | `make check-m5-t1` |
| 2 | Count completed debates | `app/observability.py` 32 | 10 min | `make check-m5-t2` |
| 3 | Let Prometheus collect from the app | `monitoring/prometheus/prometheus.yml` 9 | 5 min | `make check-m5-t3` |
| 4 | The alert threshold | `monitoring/prometheus/alerts.yml` 10 | 10 min | `make check-m5-t4` |
| 5 | Load test | `loadtest/debate.js` 12; `loadtest/RESULTS.md` 53 | 20 min | `make check-m5-t5` |

All five at once: `make check-m5`. Without `make` (Windows): `python scripts/check.py m5-t1` or `m5`.
A check prints `PASS` or `FAIL` and one reason. After a `FAIL`, `make` adds its own `Error` line; ignore it.

Line numbers are for `main` before anyone changed it. If they moved, search for the TODO text.

## Your 5 tasks

### Task 1: Request ID in the logs

**Where:** `app/observability.py`, line 52

**What to do:** Add the request ID to the log line, so all lines of one request can be found together.

**Hint:** The dictionary `line` in `JsonFormatter.format` becomes the JSON. `request_id` is a `ContextVar`, defined near
the top of the file; `.get()` gives the value for the current request.

**Check:** `make check-m5-t1`

### Task 2: Count completed debates

**Where:** `app/observability.py`, line 32

**What to do:** Two spots in the same file. At the TODO, create the counter `da_debates_completed_total`. Then increase it in the
function `debate_completed()` below; `main.py` already calls that function after each verdict.

**Hint:** The line below the TODO, `JUDGE_JSON_FAILURES`, is a counter with the same form. A counter goes up by one with
`.inc()`.

**Check:** `make check-m5-t2`

### Task 3: Let Prometheus collect from the app

**Where:** `monitoring/prometheus/prometheus.yml`, line 9

**What to do:** The list of targets is empty. Add the app, so Prometheus reads `/metrics` every 15 seconds.

**Hint:** Inside Docker, containers find each other by service name, not by `localhost`. Use the service name from
`docker-compose.yml` and the port inside the container, as one string in quotes.

**Check:** `make check-m5-t3`

### Task 4: The alert threshold

**Where:** `monitoring/prometheus/alerts.yml`, line 10

**What to do:** Two numbers are placeholders. The alert must fire when more than 5% of the requests fail, for 5 minutes. Replace
`999` and `99h`.

**Hint:** The rule divides failed requests by all requests, so the result is between 0 and 1. Durations are written like
`30s` or `2h`. The check then simulates six situations with Prometheus' own test tool.

**Check:** `make check-m5-t4`

### Task 5: Load test

**Where:** `loadtest/debate.js`, line 12; `loadtest/RESULTS.md`, line 53

**What to do:** Set the number of users and the duration in the k6 script. Run it against the real stack, then fill in the table
"Member 5's run" in `loadtest/RESULTS.md` with your own numbers.

**Hint:** Start with 2 users and 3 minutes. Start the app with `docker compose up -d` and wait until the page says the model
is ready. Then:
```bash
docker run --rm -i --network container:devils-advocate-app-1 \
  grafana/k6:2.4.0 run - < loadtest/debate.js
```
(In PowerShell: `Get-Content loadtest/debate.js | docker run --rm -i --network container:devils-advocate-app-1
grafana/k6:2.4.0 run -`.) The run takes longer than the duration, because started debates may finish. k6 prints
`debates_completed`, `objection_seconds` with `p(95)`, and `checks_succeeded`. A red cross at `p(95)<30` is a
result, not a mistake: it means your computer is too slow for that many users. Write down what you measured.

**Check:** `make check-m5-t5`

## Why it is built this way

This covers your whole area, not only the 5 tasks. Read it before you present.

- **JSON logs.** A tool can filter `status >= 500` without guessing at text. The request ID links every line of one
  request, so one failed debate can be followed among many.
- **The request ID travels in a `ContextVar`.** Each request has its own value even though one thread serves many at
  once, and no function needs an extra parameter. Lines outside a request (startup, model check) show `-`.
- **An incoming `X-Request-ID` is kept only if it is short and plain.** It goes into the logs, so free text would let
  a caller write junk there.
- **Path labels use the template** `/api/debates/{debate_id}`, not the real URL. Otherwise every debate would create
  new time series until Prometheus ran out of memory.
- **Failed streams are counted separately.** A streamed answer sends status 200 before the first word. If the model
  fails halfway, the status still says 200. The alert adds `da_llm_errors_total` so these are not missed.
- **`or vector(0)` in the alert.** If the app is dead there is no metric at all, and a comparison with nothing never
  fires. This turns "missing" into 0, so a dead app fires too.
- **`/health` and `/metrics` are left out of the error rate.** They succeed every few seconds and would hide real
  failures on a quiet service.
- **Grafana is bound to localhost, and Prometheus has no port at all.** The default login is `admin` / `admin`.

## Everything in your area (finished version)

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | JSON logs with a request ID on every line | `app/observability.py` | One JSON object per line; the ID is also returned as the `X-Request-ID` header |
| 2 | `/metrics` | `app/observability.py`, `app/main.py` | See the table below |
| 3 | Prometheus and Grafana, one dashboard | profile `monitoring`, `monitoring/` | Dashboard "Devil's Advocate" is there on first login |
| 4 | One alert rule | `monitoring/prometheus/alerts.yml` | Model not ready, or more than 5% errors, for 5 minutes |
| 5 | k6 load test and results | `loadtest/debate.js`, `loadtest/RESULTS.md` | **2 simultaneous debates** on the default settings |

| Metric | Meaning |
|--------|---------|
| `da_http_requests_total` | Requests by method, path and status |
| `da_http_request_duration_seconds` | Latency, to the last byte |
| `da_llm_response_seconds` | LLM time by kind: objection, judge, safety |
| `da_debates_completed_total` | Debates that got a verdict |
| `da_judge_json_failures_total` | Judge replies that were malformed |
| `da_llm_errors_total`, `da_model_ready` | Used by the alert |

## Commands to demonstrate

These show the finished state, so some work only when your tasks are done.

```bash
docker compose --profile monitoring up -d
python scripts/play_debate.py                          # make some data
docker compose logs --no-log-prefix app | tail -3      # JSON lines
curl -si -H 'X-Request-ID: demo-1' localhost:8000/api/personas | grep -i x-request-id
docker compose logs --no-log-prefix app | grep demo-1
curl -s localhost:8000/metrics | grep ^da_

# dashboard: http://localhost:3000  (admin / admin), Dashboards, "Devil's Advocate"

# alert rule tests
docker run --rm --entrypoint promtool -v "$PWD/monitoring/prometheus:/p:ro" -w /p \
  prom/prometheus:v3.17.0 test rules alerts_test.yml
```

On a server, reach Grafana through SSH: `ssh -L 3000:localhost:3000 deploy@HOST`, then open http://localhost:3000.

## Five questions a teacher might ask

1. **What is the difference between logs and metrics?**
   Metrics are numbers over time: cheap, good for graphs and alerts, and they say *that* something is wrong. Logs are
   single events with detail, and they say *what* went wrong. You go from the alert, to the dashboard, to the logs.
2. **Why p95 and not the average?**
   An average hides the slow cases. With p95 = 20 s, one request in twenty takes longer than that, which is what
   unhappy users feel. Histograms store counts per bucket, so Prometheus can estimate any percentile later.
3. **Why does the alert wait 5 minutes?**
   A restart or one failed request should not wake anyone. `for: 5m` means the condition must hold the whole time.
   The cost is that a real outage is reported 5 minutes late.
   A first start that downloads the model for longer than 5 minutes also fires it. That is correct: users cannot play.
4. **How many users can one host handle, and how do you know?**
   Two simultaneous debates with the default settings, measured with k6. "Handles" was defined first: no errors, and
   95% of objections within 30 s. The model is the bottleneck; with a mocked model the app handled 100.
5. **What is missing for real production?**
   Notifications, logs stored outside the host (today they disappear with the container), and monitoring from another
   machine, because if this host dies its Prometheus dies with it.

## What was tested on the finished version, and what was not

Tested: log lines from a real debate all parse as JSON with a request ID; Prometheus scrapes the app; the dashboard
shows real data; the alert rule passes six simulated scenarios with `promtool`; the load test ran at 1, 2, 4 and 8
users with the real model (twice) and 50, 100 and 200 with a mocked one.

The alert was also seen on the live stack: with ollama stopped it was pending within 30 s, firing 5 minutes later, and
cleared about 3 minutes after ollama came back.

**Not done: nobody is notified when the alert fires.** It shows in Prometheus and on the dashboard. Email or chat needs Alertmanager or a Grafana
contact point, which needs an address to send to.

## Check by hand when all members are merged

- [ ] `docker compose up -d` without a profile still starts only 2 containers.
- [ ] Every line of `docker compose logs --no-log-prefix app` is JSON with a `request_id`.
- [ ] The `demo-1` commands above show the same ID in the response header and in the log.
- [ ] `curl localhost:8000/metrics | grep ^da_` lists all the metrics in the table.
- [ ] The dashboard has numbers in every panel after one debate (graphs need a minute or two).
- [ ] See the alert fire: `docker compose stop ollama`, wait about 6 minutes, the "Alert" panel turns red.
      Then `docker compose start ollama`: it goes green again.
- [ ] Run k6 with `VUS=2` on your own machine and compare with `loadtest/RESULTS.md`. Other hardware, other numbers.
- [ ] `RATE_LIMIT_PER_MINUTE` is back to 60 in `.env` after the load test.
- [ ] Change the Grafana password before anyone outside your machine can reach it.
- [ ] Decide with the team where alerts should be sent.

Stuck for more than 20 minutes? Ask the team first. The finished version is in the branch `solution`:
`git diff origin/main origin/solution -- app/observability.py` shows the answer. You must be able to explain every line you hand in.
