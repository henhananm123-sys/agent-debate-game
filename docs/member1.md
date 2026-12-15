# Member 1: Images

Branch `member1-images`. Files: `Dockerfile`, `.dockerignore`, `Makefile`, `requirements.in`, `requirements.txt`.

## What was built

| # | Task | Where | Result |
|---|------|-------|--------|
| 1 | Multi-stage Dockerfile, final image under 200 MB | `Dockerfile` | 4 stages; final image measured at **92 MB** |
| 2 | Non-root user, read-only root filesystem | `Dockerfile` (`USER 10001:10001`), `make run` (`--read-only`) | Runs as uid 10001; only `/data` and `/tmp` are writable |
| 3 | `.dockerignore`, pinned base image and dependencies | `.dockerignore`, `Dockerfile` `ARG PYTHON_IMAGE`, `requirements.txt` | Base pinned by tag and digest; every Python package pinned with `==` |
| 4 | `HEALTHCHECK` that calls `/health` | `Dockerfile` | Container reports `healthy` about 20 s after start |
| 5 | Makefile targets | `Makefile` | `build`, `run`, `test`, `clean`, `image-size` (plus `help`) |

## Why each choice was made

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

## Commands to demonstrate

```bash
make help                       # list the targets
make build                      # build devils-advocate:local
make image-size                 # prints "devils-advocate:local is 92 MB (limit 200 MB)", fails if over
make test                       # ruff + unit tests inside a container
make run LLM_MODEL=<a model you have in Ollama>     # then open http://localhost:8000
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

## Checklist before merging (do these by hand)

- [ ] `make image-size` prints a size under 200 MB and exits 0.
- [ ] `make test` ends with all tests `passed` and ruff prints `All checks passed!`.
- [ ] `make run` starts; `http://localhost:8000` shows the start screen.
- [ ] `docker exec devils-advocate id` shows `uid=10001`, not root.
- [ ] `docker exec devils-advocate touch /srv/x` fails with "Read-only file system".
- [ ] `docker inspect devils-advocate --format '{{.State.Health.Status}}'` shows `healthy` within 30 s.
- [ ] `docker run --rm devils-advocate:local pip --version` fails (pip is not in the final image).
- [ ] The `FROM` line has both a version tag and an `@sha256:` digest; `requirements.txt` has no line without `==`.
- [ ] `docker build` with a file named `.env` in the folder: `docker run --rm devils-advocate:local ls -a /srv` does not show it.
- [ ] `make clean` removes the images and the `devils-advocate-data` volume.
