# TODO(member1-task3): replace the moving tag 3.12-alpine with an exact version tag like X.Y.Z-alpineA.B
ARG PYTHON_IMAGE=python:3.12-alpine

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
# TODO(member1-task1): create user "app" with uid and gid 10001, chown /data to it, and switch to it with USER
RUN mkdir /data
COPY --from=slim /venv /venv
WORKDIR /srv
COPY app ./app
VOLUME /data
EXPOSE 8000
# TODO(member1-task4): add a HEALTHCHECK that calls http://127.0.0.1:8000/health with Python (there is no curl)
CMD ["python", "-m", "app.server"]
