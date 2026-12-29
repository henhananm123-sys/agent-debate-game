# Member 2: Compose and configuration

You own how the containers run together: the network, the data, the settings and the limits.

The project is finished except for 6 small pieces that you write yourself. Each one is marked in the code with
`TODO(member2-taskT)`. Work in your own branch `member2-tasks`; the exact git steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

For each task: read it, change the file, **delete the TODO comment**, run the check, commit.

All your checks except tasks 3 and 6 need Docker running, but they only read the file: no container is started.

| Task | What | File and line | Time | Check |
|---|---|---|---|---|
| 1 | Private network | `docker-compose.yml` 24, 53, 70, 99, 117 | 10 min | `python scripts/check.py m2-t1` |
| 2 | Named volumes | `docker-compose.yml` 69, 116, 165 | 10 min | `python scripts/check.py m2-t2` |
| 3 | Document every setting | `.env.example` 6 | 20 min | `python scripts/check.py m2-t3` |
| 4 | Restart policy and memory limits | `docker-compose.yml` 36, 109 | 10 min | `python scripts/check.py m2-t4` |
| 5 | Profiles for the optional services | `docker-compose.yml` 131, 143 | 5 min | `python scripts/check.py m2-t5` |
| 6 | Let Prometheus collect from the backend | `monitoring/prometheus/prometheus.yml` 9 | 5 min | `python scripts/check.py m2-t6` |

All six at once: `python scripts/check.py m2`. Run it in the project folder. If `python` is not found, type `py`.
A check prints `PASS` or `FAIL` and one reason.

Line numbers are for `main` before anyone changed it. If they moved, search for the TODO text.

## Your 6 tasks

### Task 1: Private network

**Where:** `docker-compose.yml`, line 24; `docker-compose.yml`, line 53; `docker-compose.yml`, line 70; `docker-compose.yml`, line 99; `docker-compose.yml`, line 117

**What to do:** Five spots in the same file. Put `frontend`, `backend`, `db`, `gateway` and `ollama` on the network `private`, which is already
declared at the bottom. Then delete the `ports:` of `ollama` (two lines), so nobody outside can use the model.

**Hint:** Look at how the `prometheus` service further down does it: one line. Keep the `ports:` of `frontend`. Do all five in
one go: a service that is left out cannot find the others any more.

**Check:** `python scripts/check.py m2-t1`

### Task 2: Named volumes

**Where:** `docker-compose.yml`, line 69; `docker-compose.yml`, line 116; `docker-compose.yml`, line 165

**What to do:** Without volumes, the debate history and the 2 GB model are lost whenever the containers are replaced. Mount
`app_data` at `/var/lib/postgresql` in `db`, mount `ollama_models` at `/root/.ollama` in `ollama`, and declare both names in
the `volumes:` block at the bottom. Three spots, same file.

**Hint:** The `grafana` service shows the form `- name:/path` under `volumes:`. In the block at the bottom, a name
followed by `:` and nothing else is enough.

**Check:** `python scripts/check.py m2-t2`

### Task 3: Document every setting

**Where:** `.env.example`, line 6

**What to do:** Eight variables that `docker-compose.yml` uses are missing from `.env.example`. Add them, each with its default
value and one comment line above it that says what it does.

**Hint:** Run the check first: it lists the missing names. The default of each one is in `docker-compose.yml`, after the
dash: `${LLM_MODEL-llama3.2:3b}`. What they do is in the README and in `app/config.py`. `LLM_API_KEY` stays empty:
this file is public.

**Check:** `python scripts/check.py m2-t3`

### Task 4: Restart policy and memory limits

**Where:** `docker-compose.yml`, line 36; `docker-compose.yml`, line 109

**What to do:** Two spots in the same file. Give `backend` and `ollama` the restart policy `unless-stopped` and a `mem_limit`, so they
come back after a reboot and cannot use up all the memory.

**Hint:** `restart:` and `mem_limit:` are each one line, as in the `db` service. Take the limit from a variable with a
default, the way `cpus:` does right there: `BACKEND_MEM_LIMIT` with 256m, `OLLAMA_MEM_LIMIT` with 4g.

**Check:** `python scripts/check.py m2-t4`

### Task 5: Profiles for the optional services

**Where:** `docker-compose.yml`, line 131; `docker-compose.yml`, line 143

**What to do:** `prometheus` and `grafana` have the placeholder profile `todo`. Replace it: both belong to `monitoring`. Two
spots, same file.

**Hint:** Check the result yourself: `docker compose --profile monitoring config --services` must list prometheus and
grafana, and `docker compose config --services` must list only frontend, backend, db, gateway and ollama.

**Check:** `python scripts/check.py m2-t5`

### Task 6: Let Prometheus collect from the backend

**Where:** `monitoring/prometheus/prometheus.yml`, line 9

**What to do:** The list of targets is empty. Add the backend, so Prometheus reads `/metrics` every 15 seconds.

**Hint:** Inside Docker, containers find each other by service name, not by `localhost`. Use the service name from
`docker-compose.yml` and the port inside the container, as one string in quotes.

**Check:** `python scripts/check.py m2-t6`

## Why it is built this way

This covers your whole area, not only your tasks. Read it before you present. Monitoring is shared by all four
members: read [monitoring.md](monitoring.md) too. How the app itself works is in the [design document](DESIGN.md).

- **Frontend and backend are two containers.** The frontend (nginx) has the page and the only open port. The backend (Python)
  has the rules, the database queries and the AI prompts, and nobody outside can reach it directly.
- **One user-defined bridge network, a port only on frontend.** Containers on the same network reach each other by service
  name (`http://gateway:8000`, `db:5432`). A service without `ports:` cannot be reached from outside the host at all.
  So the database and the model server are private by construction, not by firewall rule.
- **PostgreSQL between the backend and the data.** A file on a volume can be used safely by one program only. A database server
  can serve several, and it can be backed up while people play. Only `db` mounts `app_data`; the backend has no volume.
- **A gateway between the backend and ollama.** The model answers one question at a time. The gateway keeps the queue, says
  no at once when more than `GATEWAY_MAX_WAITING` questions wait, and is the only service that gets `LLM_BASE_URL` and
  `LLM_API_KEY`. It runs the same image as the backend with another `command:`, so it is no extra image to build and scan.
- **Not `internal: true`.** An internal network has no route to the internet. Ollama needs the internet once, to
  download the model, and a published port does not work on an internal-only network. After the first download you
  could move ollama to an internal network; that is a hardening step, noted here, not done.
- **Named volumes, not bind mounts.** Docker manages the path and the permissions, the compose file works unchanged
  on Linux, macOS and Windows, and the user inside the container owns the volume from the first start.
- **`${VAR-default}`, with a single dash.** The task says "one command: `docker compose up`" and also "fail clearly
  on a missing value". These pull in opposite directions, so the rule is:
  - No `.env` at all, or a line deleted: the default in the compose file is used. One command still works.
  - A line left empty (`LLM_MODEL=`): the single-dash form passes the empty value through (`:-` would hide it), and
    the backend refuses to start and names the variable.
  - The backend itself has **no fallback in code** for `LLM_MODEL` and for the place of the data (`DATABASE_URL` or
    `DB_PATH`). `docker run` of the bare image without a model stops with a clear message.
- **The database password** is the variable `DB_PASSWORD`. PostgreSQL reads it only on the very first start, so changing
  it later in `.env` alone locks the backend out. The database has no port, so only our own containers can try it at all.
- **Validation collects every problem before failing.** Fixing a config one error per restart is slow. The message
  lists all of them and points to `.env.example`. Exit code 78 is the conventional "configuration error" code.
- **`depends_on: condition: service_healthy`.** Plain `depends_on` only waits for the container to *start*. With the
  health condition the backend starts only after `pg_isready` succeeds in `db`, and the gateway only after `ollama list`
  succeeds in `ollama`. The backend waits for the gateway only to start, because it tries again by itself.
  The backend does **not** wait for the model download: it starts, pulls the model itself and shows "model is loading"
  in the UI and in `/health`. Blocking the whole app for a 2 GB download would look like a hang.
- **Limits.** `mem_limit` stops one container taking the host down. The default model needs about 3 GB, so ollama
  gets 4 GB. `OLLAMA_CPUS` defaults to 2 because Docker refuses a limit higher than the host's CPU count, and 2 is
  safe on a small VM or a CI runner; raise it in `.env` on a bigger host (it directly speeds up the model).
- **`OLLAMA_THREADS` must match `OLLAMA_CPUS`.** A CPU limit is a time quota: the container still *sees* every host
  core. On the 16-thread test laptop the runtime started 8 threads inside a 2-CPU quota, and they kept being paused
  while waiting for each other. Measured on `llama3.2:3b`:

  | CPU limit | threads | tokens per second |
  |-----------|---------|-------------------|
  | 2 | 8 (automatic) | 1.2 |
  | 4 | 8 (automatic) | 3.4 |
  | 8 | 8 (automatic) | 5.1 |
  | 2 | **2 (matched)** | **7.9** |

  So the limit plus `LLAMA_ARG_THREADS` is faster than four times the CPU without it. Each number is a single run on
  one laptop; the direction is what matters.
- **`restart: unless-stopped`.** The stack comes back after a crash or a reboot, but stays down if a human stopped it
  on purpose (`always` would restart it even then).
- **Hardening on the backend and the gateway:** `read_only: true`, `tmpfs: /tmp`, `cap_drop: ALL`, `no-new-privileges`.
- **Profiles.** A service with `profiles: [x]` is ignored unless `--profile x` is given. The prometheus and grafana
  services are defined here so the profile exists; the monitoring part adds their real configuration (scrape config,
  dashboard). HTTPS is not a profile, because a profile cannot add ports to a container that already runs. It is a
  second file, `compose.https.yml`.

## Everything in your area (finished version)

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Private network, only the frontend port exposed | `docker-compose.yml` network `private` | `backend`, `db`, `gateway` and `ollama` have no `ports:`; only `frontend` publishes 8000 |
| 2 | Named volumes for PostgreSQL and the Ollama models | volumes `app_data`, `ollama_models` | Data and the 2 GB model survive `docker compose down` |
| 3 | Config through `.env`, `.env.example`, startup validation | `.env.example`, `app/config.py`, `app/server.py` | A missing or bad value stops the backend with exit code 78 and a list of every problem |
| 4 | Restart policies, memory and CPU limits, `depends_on` with health | each service | `unless-stopped`; frontend 128 MB, backend 256 MB / 1 CPU, db 256 MB, gateway 128 MB, ollama 4 GB / 2 CPUs; backend starts only after db is healthy |
| 5 | Profiles: default and `monitoring` | `profiles:` on prometheus, grafana | `docker compose up` starts exactly 5 containers |

## Commands to demonstrate

These show the finished state, so some work only when your tasks are done.

```bash
docker compose config -q && echo valid          # syntax check
docker compose config --services                # frontend backend db gateway ollama (5 services)
docker compose --profile monitoring config --services   # 7 services
docker compose up -d                            # start; first run downloads the model
docker compose ps                               # frontend shows 0.0.0.0:8000->8000, the others show no host port
curl localhost:8000/health                      # model_status: loading, then ready

# clear failure on an empty value
docker compose run --rm --no-deps -e LLM_MODEL= backend
#   FATAL: Invalid configuration:
#     - LLM_MODEL is required but is missing or empty
#   Set these in .env (see .env.example) or as environment variables.

# look into the database, and at the queue of the gateway
docker compose exec db psql -U debates -c "SELECT persona, status, total FROM debates"
docker compose exec backend python -c "import httpx; print(httpx.get('http://gateway:8000/health').text)"

# limits, restart policy, private network, volumes
docker inspect devils-advocate-ollama-1 --format 'mem={{.HostConfig.Memory}} cpus={{.HostConfig.NanoCpus}} restart={{.HostConfig.RestartPolicy.Name}}'
docker network ls | grep devils-advocate_private
docker volume ls | grep devils-advocate
docker compose down && docker compose up -d     # history and the model are still there
```

## Five questions a teacher might ask

1. **How does the backend find the database without an IP address?**
   Docker runs a DNS server for every user-defined network. The service name `db` resolves to that container's
   address on the `private` network. The default bridge network does not do this, which is one reason to define
   your own.
2. **What is the difference between `expose`, `ports` and having neither?**
   `ports` publishes a container port on the host, so the outside world can reach it. `expose` is documentation only.
   With neither, the port is still reachable from other containers on the same network, and from nowhere else.
   That is the state db, gateway and ollama are in.
3. **What happens to the data on `docker compose down`? And on `down -v`?**
   `down` removes containers and the network; named volumes stay, so the history and the model are kept. `down -v`
   also deletes the volumes: the history is gone and the model is downloaded again.
4. **Why is `/health` healthy while the model is still downloading? Does `depends_on` then mean anything?**
   `depends_on` with a health condition guarantees order: the database answers before the backend starts, so the
   backend's first request does not hit a closed port. The model is a second, slower step that the backend manages and
   reports. Marking the backend unhealthy for ten minutes on first start would make every monitor and proxy treat a
   normal start as an outage.
5. **Where is a secret such as `LLM_API_KEY` kept, and what stops it leaking?**
   Only in `.env` on the machine that runs the stack. `.env` is in `.gitignore` (never committed) and the
   `.dockerignore` allow-list keeps it out of the image. Only the gateway gets it, and never logs it. For a real deployment a secrets
   manager or Docker secrets would be the next step; for a free local model the key is empty anyway.

## Check by hand when all members are merged

- [ ] `docker compose config -q` prints nothing and exits 0.
- [ ] `docker compose up -d` on a clean machine starts exactly 5 containers (`docker compose ps`).
- [ ] `docker compose ps` shows a host port only on `frontend`. From another machine, ports 5432 and 11434 are closed.
- [ ] `http://localhost:8000` shows the "model is loading" banner during the first download, then lets you start.
- [ ] `docker compose down && docker compose up -d`: History page still shows earlier debates; no second download.
- [ ] Copy `.env.example` to `.env`, set `LLM_MODEL=` (empty), `docker compose up backend`: the log shows
      `LLM_MODEL is required but is missing or empty`. Restore the value afterwards.
- [ ] Set `RATE_LIMIT_PER_MINUTE=abc` and `LLM_AUTO_PULL=maybe` together: both are named in one error message.
- [ ] `docker stats --no-stream` shows the limits (256 MiB for backend and db, 128 MiB for frontend and gateway, 4 GiB for ollama).
- [ ] `docker logs devils-advocate-ollama-1 2>&1 | grep n_threads` shows the same number as `OLLAMA_CPUS`.
- [ ] Reboot the host (or restart Docker): all five containers come back by themselves. (`docker kill` does not show
      this: Docker treats it as a manual stop.)
- [ ] `docker compose --profile monitoring up -d` adds prometheus and grafana and nothing else.
- [ ] With `-f docker-compose.yml -f compose.https.yml`, `https://localhost` answers (the browser warns).
- [ ] `.env` is not tracked: `git status` does not list it.

Stuck for more than 20 minutes? Ask the team first. The finished version is in the branch `solution`:
`git diff origin/main origin/solution -- docker-compose.yml` shows the answer. You must be able to explain every line you hand in.
