# Base image pinned by version AND digest: the tag is for humans, the digest is what is pulled.
# To update: docker pull python:<new>-alpine<ver>, then copy the digest from
#   docker image inspect python:<new>-alpine<ver> --format '{{index .RepoDigests 0}}'
# Alpine, not Debian slim: the slim base alone is 179 MB, which leaves no room under the 200 MB limit.
ARG PYTHON_IMAGE=python:3.12.16-alpine3.25@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7

# ---- builder: installs pinned dependencies into a virtualenv ----
FROM ${PYTHON_IMAGE} AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
COPY requirements.txt /tmp/requirements.txt
RUN /venv/bin/pip install --no-compile -r /tmp/requirements.txt

# ---- test: lint and unit tests (make test). Never shipped. ----
FROM builder AS test
WORKDIR /srv
COPY requirements-dev.txt pyproject.toml ./
RUN cp /tmp/requirements.txt . && /venv/bin/pip install --no-compile -r requirements-dev.txt
COPY app ./app
COPY tests ./tests
COPY scripts ./scripts
CMD ["sh", "-c", "/venv/bin/ruff check --no-cache . && /venv/bin/python -m pytest -p no:cacheprovider"]

# ---- slim: the virtualenv without pip (not needed at run time) ----
FROM builder AS slim
RUN /venv/bin/pip uninstall -y pip

# ---- runtime: no compiler, no pip, non-root, works on a read-only root filesystem ----
FROM ${PYTHON_IMAGE} AS runtime
ENV PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/debates.db
RUN addgroup -g 10001 app \
 && adduser -u 10001 -G app -H -D -s /sbin/nologin app \
 && mkdir /data && chown app:app /data
COPY --from=slim /venv /venv
WORKDIR /srv
COPY app ./app
USER 10001:10001
VOLUME /data
EXPOSE 8000
# /health answers 200 as soon as the app is up; model readiness is a field in the body.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status != 200)"]
CMD ["python", "-m", "app.server"]
