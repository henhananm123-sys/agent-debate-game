# Member 1: Images

You own how the backend becomes a Docker image: small, safe to run, and the same every time it is built.

The project is finished except for 6 small pieces that you write yourself. Each one is marked in the code with
`TODO(member1-taskT)`. Work in your own branch `member1-tasks`; the exact git steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md).

For each task: read it, change the file, **delete the TODO comment**, run the check, commit.

Tasks 1, 2, 4 and 6 need Docker running. Their first check builds the image and takes about a minute.

| Task | What | File and line | Time | Check |
|---|---|---|---|---|
| 1 | Run as a non-root user | `Dockerfile` 31 | 15 min | `python scripts/check.py m1-t1` |
| 2 | Keep secrets and junk out of the build | `.dockerignore` 2 | 5 min | `python scripts/check.py m1-t2` |
| 3 | Pin the base image | `Dockerfile` 1 | 10 min | `python scripts/check.py m1-t3` |
| 4 | Add the health check | `Dockerfile` 38 | 15 min | `python scripts/check.py m1-t4` |
| 5 | Add make image-size | `Makefile` 37 | 15 min | `python scripts/check.py m1-t5` |
| 6 | The alert threshold | `monitoring/prometheus/alerts.yml` 10 | 10 min | `python scripts/check.py m1-t6` |

All six at once: `python scripts/check.py m1`. Run it in the project folder. If `python` is not found, type `py`.
A check prints `PASS` or `FAIL` and one reason.

Line numbers are for `main` before anyone changed it. If they moved, search for the TODO text.

## Your 6 tasks

### Task 1: Run as a non-root user

**Where:** `Dockerfile`, line 31

**What to do:** Right now the container runs as root. At the TODO, replace `RUN mkdir /data` with one `RUN` that does four things:
create a group `app` (gid 10001), create a user `app` (uid 10001) in that group, make the folder `/data`, and give
`/data` to that user. Then add a `USER` line after `COPY app ./app`.

**Hint:** The image is Alpine, so the commands are `addgroup -g ID NAME` and `adduser -u ID -G GROUP -H -D NAME`.
Join commands with `&&` and end a line with `\` to continue on the next one. Use the numbers in `USER`, like
`USER uid:gid`. If the check says it cannot write to /data, you forgot `chown`.

**Check:** `python scripts/check.py m1-t1`

### Task 2: Keep secrets and junk out of the build

**Where:** `.dockerignore`, line 2

**What to do:** Docker sends the whole folder to the build, including `.env` with your settings and the full git history. Add
entries above the `!` lines so that only the files the build needs get in.

**Hint:** You can list `.env`, `.git`, `backups/` and `data/` one by one. There is also a one-character line that ignores
everything; the `!` lines below then let the needed files back in. Which of the two is safer when somebody adds a
new secret file next month?

**Check:** `python scripts/check.py m1-t2`

### Task 3: Pin the base image

**Where:** `Dockerfile`, line 1

**What to do:** `python:3.12-alpine` changes every few weeks, so two builds can give two different images. Replace it with a tag
that names the exact Python version and the exact Alpine version.

**Hint:** See which version you have now: `docker run --rm python:3.12-alpine sh -c "python -V; cat /etc/alpine-release"`.
The tag looks like `python:X.Y.Z-alpineA.B` (only the first two numbers of the Alpine version). All tags are on
https://hub.docker.com/_/python/tags. For an even stronger pin, add `@sha256:...` after the tag.

**Check:** `python scripts/check.py m1-t3`

### Task 4: Add the health check

**Where:** `Dockerfile`, line 38

**What to do:** Docker only knows that the process runs, not that the app answers. Add a `HEALTHCHECK` line that calls
`http://127.0.0.1:8000/health` and fails if there is no answer.

**Hint:** The form is `HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 CMD ["program", "argument"]`.
There is no curl in this image, but there is Python: `python -c "import urllib.request; ..."`. `urlopen(...)` raises
an error when the app is down or answers with an error, and then Python exits with code 1, which is what Docker
needs.

**Check:** `python scripts/check.py m1-t4`

### Task 5: Add make image-size

**Where:** `Makefile`, line 37

**What to do:** Add a target `image-size` that builds the image and prints its size in MB, for example
`devils-advocate:local is 92 MB`.

**Hint:** Copy the shape of the `build` target. The line under the target must start with a TAB, not spaces.
`docker image inspect IMAGE:TAG --format '{{.Size}}'` prints the size in bytes. In a Makefile write `$$` where the
shell needs `$`, for example `echo $$(( 5000000 / 1000000 )) MB`. Extra: fail when it is over 200 MB.

**Check:** `python scripts/check.py m1-t5`

### Task 6: The alert threshold

**Where:** `monitoring/prometheus/alerts.yml`, line 10

**What to do:** Two numbers are placeholders. The alert must fire when more than 5% of the requests fail, for 5 minutes. Replace
`999` and `99h`.

**Hint:** The rule divides failed requests by all requests, so the result is between 0 and 1. Durations are written like
`30s` or `2h`. The check then simulates six situations with Prometheus' own test tool.

**Check:** `python scripts/check.py m1-t6`

## Why it is built this way

This covers your whole area, not only your tasks. Read it before you present. Monitoring is shared by all four
members: read [monitoring.md](monitoring.md) too. How the app itself works is in the [design document](DESIGN.md).

- **Four stages (`builder`, `test`, `slim`, `runtime`).** `builder` installs dependencies into `/venv`. `test` adds
  pytest and ruff on top of it, so tests use exactly the dependency versions that ship. `slim` removes pip from the
  virtualenv. `runtime` starts from a clean base and copies only `/venv` and `app/`. Nothing used only at build time
  (pip, pytest, ruff, tests) reaches the final image.
- **Alpine base, not Debian slim.** The first build used `python:3.12-slim` and came to 194 MB, because that base alone
  is 179 MB. That passes the limit by 6 MB and would fail after any dependency update. `python:3.12-alpine` is 74 MB,
  and every dependency (including `pydantic-core`, which is compiled) publishes ready-made musl wheels, so no compiler
  is needed. Final size: 92 MB.
- **Pinned by digest.** A tag such as `3.12.16-alpine3.25` can be re-pushed with different content. The `sha256` digest
  cannot. The tag is kept next to it so a human can read which version it is.
- **`requirements.in` and `requirements.txt`.** The `.in` file lists the three packages we chose (FastAPI, uvicorn,
  httpx). The `.txt` file is generated from it and pins those plus everything they pull in (17 packages), so two builds
  a month apart install the same code.
- **Numeric `USER 10001:10001`.** A numeric id lets Kubernetes and Docker verify "not root" without reading
  `/etc/passwd`. A high id does not collide with a real user on the host.
- **The frontend has its own image.** `frontend/Dockerfile` is finished: the official nginx plus our page. Two small images
  with one job each can be changed, scanned and restarted alone. Your tasks are about the backend image.
- **Read-only root filesystem.** If the app is compromised, the attacker cannot change the code or drop a binary. The
  app needs to write in exactly two places: `/data` (the SQLite volume) and `/tmp` (a tmpfs). `PYTHONDONTWRITEBYTECODE=1`
  stops Python trying to write `.pyc` files next to the code.
- **Healthcheck in Python, not curl.** Alpine's Python image has no curl. Using the interpreter that is already there
  adds zero bytes. `/health` returns 200 as soon as the web server is up, even while the model is still downloading,
  because "the app is alive" and "the model is ready" are different facts; the second one is the `model_ready` field
  in the body.
- **Allow-list `.dockerignore`.** It starts with `*` (ignore everything) and then re-includes only what the build
  needs. A new file such as `.env` or a backup can never slip into an image by accident.
- **`make run` does not auto-download a model.** It points the app at an Ollama on your own machine
  (`host.docker.internal`). Downloading 2 GB into someone's personal Ollama without asking is rude, so
  `LLM_AUTO_PULL` is `false` for this target only.

## Everything in your area (finished version)

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Multi-stage Dockerfile, final image under 200 MB | `Dockerfile` | 4 stages; final image measured at **92 MB** |
| 2 | Non-root user, read-only root filesystem | `Dockerfile` (`USER 10001:10001`), `make run` (`--read-only`) | Runs as uid 10001; only `/data` and `/tmp` are writable |
| 3 | `.dockerignore`, pinned base image and dependencies | `.dockerignore`, `Dockerfile` `ARG PYTHON_IMAGE`, `requirements.txt` | Base pinned by tag and digest; every Python package pinned with `==` |
| 4 | `HEALTHCHECK` that calls `/health` | `Dockerfile` | Container reports `healthy` about 20 s after start |
| 5 | Makefile targets | `Makefile` | `build`, `run`, `test`, `clean`, `image-size` (plus `help`) |

## Commands to demonstrate

These show the finished state, so some work only when your tasks are done.

```bash
make help                       # list the targets
make build                      # build devils-advocate:local
make image-size                 # prints "devils-advocate:local is 92 MB (limit 200 MB)", fails if over
make test                       # ruff + unit tests inside a container
make run LLM_MODEL=<a model you have in Ollama>     # then open http://localhost:8000/health
make clean

# prove non-root, read-only, healthy (while "make run" is running in another terminal)
docker exec devils-advocate id                      # uid=10001(app)
docker exec devils-advocate touch /srv/x            # "Read-only file system"
docker exec devils-advocate touch /data/ok          # works: the volume is writable
docker inspect devils-advocate --format '{{.State.Health.Status}}'   # healthy
docker history devils-advocate:local                # the layers and their sizes
```

On Windows without `make`, run the `docker build` and `docker run` lines from the Makefile directly.

## Five questions a teacher might ask

1. **Why multi-stage instead of one stage?**
   One stage would ship pip, the test tools and any build leftovers. Each of those is extra size and extra attack
   surface. With stages, the final image is built from a clean base plus two `COPY` lines, so what ships is exactly
   the virtualenv and the app code.
2. **What breaks if you remove `--tmpfs /tmp` but keep `--read-only`?**
   Anything that needs a temporary file fails with "Read-only file system". The app itself only writes to `/data`,
   but Python's `tempfile` and some libraries expect `/tmp` to exist and be writable. A tmpfs gives them a writable
   place that lives in memory and disappears with the container.
3. **The container runs as uid 10001. How can it write to the `/data` volume?**
   The Dockerfile creates `/data` and runs `chown app:app /data` before `VOLUME /data`. When Docker creates a new
   named volume it copies the ownership of the directory in the image, so the volume is owned by 10001.
4. **Why does the healthcheck return healthy while the model is still loading?**
   A failing healthcheck tells Docker the container is broken. A model download is not a fault, it is a wait. If the
   check failed during the download, anything depending on a healthy app would treat a normal first start as a crash.
   Readiness of the model is reported separately in the JSON body and shown in the UI.
5. **Alpine uses musl instead of glibc. Is that a risk?**
   It can be: packages without musl wheels must be compiled, which is slow and needs a compiler. Here all 17
   dependencies install from wheels (checked: the build has no compiler and succeeds). If a future dependency has no
   musl wheel, the options are to add a build stage with `gcc` or to move to a distroless Debian base.

## Check by hand when all members are merged

- [ ] `make image-size` prints a size under 200 MB and exits 0.
- [ ] `make test` ends with all tests `passed` and ruff prints `All checks passed!`.
- [ ] `make run` starts; `http://localhost:8000/health` answers. (The page is in the frontend: `docker compose up`.)
- [ ] `docker exec devils-advocate id` shows `uid=10001`, not root.
- [ ] `docker exec devils-advocate touch /srv/x` fails with "Read-only file system".
- [ ] `docker inspect devils-advocate --format '{{.State.Health.Status}}'` shows `healthy` within 30 s.
- [ ] `docker run --rm devils-advocate:local pip --version` fails (pip is not in the final image).
- [ ] The `FROM` line has both a version tag and an `@sha256:` digest; `requirements.txt` has no line without `==`.
- [ ] `docker build` with a file named `.env` in the folder: `docker run --rm devils-advocate:local ls -a /srv` does not show it.
- [ ] `make clean` removes the images and the `devils-advocate-data` volume.

Stuck for more than 20 minutes? Ask the team first. The finished version is in the branch `solution`:
`git diff origin/main origin/solution -- Dockerfile` shows the answer. You must be able to explain every line you hand in.
