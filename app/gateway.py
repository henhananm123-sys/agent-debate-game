"""AI gateway: the only service that talks to the AI model. Entry point: python -m app.gateway

The app sends every question here. The gateway puts the questions in a queue, sends them on one by
one, and passes the answer back word by word. So the model is never overloaded, a full queue gives a
quick, clear answer, and only this service knows the address and the key of the AI provider.
"""
import asyncio
import logging
import os
import sys
import time

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .config import ConfigError, GatewaySettings, load_gateway_settings
from .observability import RequestMiddleware, setup_logging

log = logging.getLogger("da.gateway")
CONNECT_TRIES = 3


class Line:
    """At most `parallel` questions run, at most `max_waiting` wait. First come, first served."""

    def __init__(self, parallel: int, max_waiting: int):
        self._slots = asyncio.Semaphore(parallel)
        self.max_waiting = max_waiting
        self.waiting = 0
        self.running = 0

    def full(self) -> bool:
        return self._slots.locked() and self.waiting >= self.max_waiting

    async def enter(self):
        self.waiting += 1
        try:
            await self._slots.acquire()
        finally:
            self.waiting -= 1
        self.running += 1

    def leave(self):
        self.running -= 1
        self._slots.release()


class PassThrough(StreamingResponse):
    """Sends the upstream answer on and always cleans up, also when the reader goes away early."""

    def __init__(self, upstream: httpx.Response, cleanup):
        super().__init__(
            upstream.aiter_raw(),
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type"),
        )
        self._cleanup = cleanup

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self._cleanup()


def create_gateway(settings: GatewaySettings, transport=None) -> FastAPI:
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
    http = httpx.AsyncClient(
        headers=headers, transport=transport, timeout=httpx.Timeout(settings.llm_timeout, connect=5)
    )
    line = Line(settings.parallel, settings.max_waiting)
    app = FastAPI(title="AI gateway", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RequestMiddleware)
    app.state.line = line

    async def forward(method: str, url: str, body: bytes = b"", timeout=httpx.USE_CLIENT_DEFAULT):
        """Open the upstream request. Tries again only if there was no connection at all."""
        request = http.build_request(
            method, url, content=body, headers={"Content-Type": "application/json"}, timeout=timeout
        )
        for attempt in range(1, CONNECT_TRIES + 1):
            try:
                return await http.send(request, stream=True)
            except httpx.ConnectError:
                if attempt == CONNECT_TRIES:
                    raise
                await asyncio.sleep(0.5 * attempt)

    @app.exception_handler(httpx.HTTPError)
    async def upstream_failed(request: Request, exc: httpx.HTTPError):
        log.warning("AI model did not answer: %r", exc)
        slow = isinstance(exc, httpx.TimeoutException)
        return JSONResponse({"detail": "the AI model did not answer"}, status_code=504 if slow else 502)

    @app.get("/health")
    async def health():
        return {"status": "ok", "running": line.running, "waiting": line.waiting}

    @app.get("/v1/models")
    async def models():
        upstream = await forward("GET", f"{settings.llm_base_url}/models", timeout=10)
        return PassThrough(upstream, upstream.aclose)

    @app.post("/api/pull")
    async def pull(request: Request):
        """Download a model. Only Ollama has this; it does not use the queue and may take minutes."""
        root = settings.llm_base_url.removesuffix("/v1")
        upstream = await forward("POST", f"{root}/api/pull", await request.body(), timeout=None)
        return PassThrough(upstream, upstream.aclose)

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        body = await request.body()
        if line.full():
            log.warning("queue is full, question refused")
            return JSONResponse({"detail": "too many questions are waiting"}, 503, headers={"Retry-After": "30"})
        start = time.perf_counter()
        await line.enter()
        try:
            waited = time.perf_counter() - start
            if waited > 1:
                log.info("question waited %.1f s", waited)
            if await request.is_disconnected():  # nobody is listening any more: do not ask the model
                line.leave()
                return JSONResponse({"detail": "the caller went away"}, status_code=499)
            upstream = await forward("POST", f"{settings.llm_base_url}/chat/completions", body)
        except BaseException:
            line.leave()
            raise

        async def done():
            line.leave()
            await upstream.aclose()

        return PassThrough(upstream, done)

    return app


def main():
    setup_logging(os.environ.get("LOG_LEVEL", "INFO"))
    try:
        settings = load_gateway_settings()
    except ConfigError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        sys.exit(78)  # EX_CONFIG
    uvicorn.run(create_gateway(settings), host="0.0.0.0", port=8000, log_config=None, access_log=False)


if __name__ == "__main__":
    main()
