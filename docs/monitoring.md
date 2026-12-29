# Monitoring: shared by all four members

This part has no owner. Each of you writes a piece of it, and all of you must be able to explain it.

| Piece | Who | Check |
|---|---|---|
| The alert threshold | Member 1, task 6 | `python scripts/check.py m1-t6` |
| Prometheus collects from the backend | Member 2, task 6 | `python scripts/check.py m2-t6` |
| Request ID in the logs | Member 3, task 6 | `python scripts/check.py m3-t6` |
| Count completed debates | Member 3, task 7 | `python scripts/check.py m3-t7` |
| Load test | Member 4, task 6 | `python scripts/check.py m4-t6` |

## Why it is built this way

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
- **`or vector(0)` in the alert.** If the backend is dead there is no metric at all, and a comparison with nothing never
  fires. This turns "missing" into 0, so a dead backend fires too.
- **`/health` and `/metrics` are left out of the error rate.** They succeed every few seconds and would hide real
  failures on a quiet service.
- **Grafana is bound to localhost, and Prometheus has no port at all.** The default login is `admin` / `admin`.

## Everything in this area (finished version)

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

These show the finished state, so some work only when all pieces above are done.

```bash
docker compose --profile monitoring up -d
python scripts/play_debate.py                          # make some data
docker compose logs --no-log-prefix backend | tail -3      # JSON lines
curl -si -H 'X-Request-ID: demo-1' localhost:8000/api/personas | grep -i x-request-id
docker compose logs --no-log-prefix backend | grep demo-1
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

Tested: log lines from a real debate all parse as JSON with a request ID; Prometheus scrapes the backend; the dashboard
shows real data; the alert rule passes six simulated scenarios with `promtool`; the load test ran at 1, 2, 4 and 8
users with the real model (twice) and 50, 100 and 200 with a mocked one.

The alert was also seen on the live stack: with ollama stopped it was pending within 30 s, firing 5 minutes later, and
cleared about 3 minutes after ollama came back.

**Not done: nobody is notified when the alert fires.** It shows in Prometheus and on the dashboard. Email or chat needs Alertmanager or a Grafana
contact point, which needs an address to send to.

## Check by hand when all members are merged

- [ ] `docker compose up -d` without a profile still starts only 5 containers.
- [ ] Every line of `docker compose logs --no-log-prefix backend` is JSON with a `request_id`.
- [ ] The `demo-1` commands above show the same ID in the response header and in the log.
- [ ] `curl localhost:8000/metrics | grep ^da_` lists all the metrics in the table.
- [ ] The dashboard has numbers in every panel after one debate (graphs need a minute or two).
- [ ] See the alert fire: `docker compose stop ollama`, wait about 6 minutes, the "Alert" panel turns red.
      Then `docker compose start ollama`: it goes green again.
- [ ] Run k6 with `VUS=2` on your own machine and compare with `loadtest/RESULTS.md`. Other hardware, other numbers.
- [ ] `RATE_LIMIT_PER_MINUTE` is back to 60 in `.env` after the load test.
- [ ] Change the Grafana password before anyone outside your machine can reach it.
- [ ] Decide with the team where alerts should be sent.
