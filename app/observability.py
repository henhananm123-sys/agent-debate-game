"""Structured logs, request IDs and Prometheus metrics."""
import json
import logging
import re
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from prometheus_client import Counter, Gauge, Histogram

# "-" marks lines that do not belong to a request (startup, the model watcher).
request_id: ContextVar[str] = ContextVar("request_id", default="-")

log = logging.getLogger("da.request")

REQUESTS = Counter("da_http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram(
    "da_http_request_duration_seconds",
    "Time until the last byte of the response (streams included)",
    ["path"],
    buckets=(0.005, 0.025, 0.1, 0.5, 1, 2.5, 5, 10, 20, 40, 80, 160, 300),
)
LLM_TIME = Histogram(
    "da_llm_response_seconds",
    "Time for one complete LLM answer",
    ["kind"],  # objection | judge | safety
    buckets=(0.25, 0.5, 1, 2.5, 5, 10, 20, 40, 80, 160, 300),
)
LLM_ERRORS = Counter("da_llm_errors_total", "LLM calls that failed", ["kind"])
# TODO(member5-task2): create the Counter da_debates_completed_total here, and increase it in debate_completed() below
JUDGE_JSON_FAILURES = Counter("da_judge_json_failures_total", "Judge replies rejected as malformed JSON")
MODEL_READY = Gauge("da_model_ready", "1 when the model can answer, else 0")

# Create the series at 0, so the first failure shows up as an increase and not as a new series.
for _kind in ("objection", "judge", "safety"):
    LLM_ERRORS.labels(_kind)
    LLM_TIME.labels(_kind)


def debate_completed():
    """main.py calls this each time a debate gets its verdict."""


class JsonFormatter(logging.Formatter):
    def format(self, record):
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            # TODO(member5-task1): add the key "request_id" with the ID of the current request
            "message": record.getMessage(),
        }
        line.update(getattr(record, "fields", {}))
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def setup_logging(level: str = "INFO"):
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per LLM call is noise


@contextmanager
def llm_call(kind: str):
    """Time one LLM call; count it as an error if it raises LLMError (or anything else)."""
    start = time.perf_counter()
    try:
        yield
    except Exception:
        LLM_ERRORS.labels(kind).inc()
        raise
    LLM_TIME.labels(kind).observe(time.perf_counter() - start)


class RequestMiddleware:
    """Gives every request an ID, then logs and measures it once the response is finished.

    Plain ASGI (not BaseHTTPMiddleware), so a streamed answer is measured to its last token.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        # accept a caller's ID only if it is short and plain: it ends up in the logs
        rid = incoming if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", incoming) else uuid.uuid4().hex[:16]
        token = request_id.set(rid)
        status = 500
        start = time.perf_counter()

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-request-id", rid.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            seconds = time.perf_counter() - start
            # the route template (/api/debates/{debate_id}), never the raw URL: raw URLs would
            # create one time series per debate
            path = getattr(scope.get("route"), "path", None) or "other"
            REQUESTS.labels(scope["method"], path, str(status)).inc()
            LATENCY.labels(path).observe(seconds)
            quiet = path in ("/health", "/metrics") and status < 400
            log.log(
                logging.DEBUG if quiet else logging.INFO,
                "request",
                extra={
                    "fields": {
                        "method": scope["method"],
                        "path": scope["path"],
                        "status": status,
                        "duration_ms": round(seconds * 1000, 1),
                    }
                },
            )
            request_id.reset(token)
