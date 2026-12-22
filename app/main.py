"""Devil's Advocate: FastAPI app serving the API and the static frontend."""
import asyncio
import json
import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field, field_validator

from . import observability as obs
from . import prompts, safety
from .config import Settings, load_settings
from .db import DatabaseError, open_database
from .judge import JudgeError, judge_with_retry
from .llm import LLMClient, LLMError, ModelState
from .ratelimit import RateLimiter

log = logging.getLogger("da.app")
STATIC = Path(__file__).parent / "static"
DECISION_MAX = 500
REPLY_MAX = 1000


class _Text(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, value):
        return value.strip() if isinstance(value, str) else value


class NewDebate(_Text):
    decision: str = Field(min_length=1, max_length=DECISION_MAX)
    persona: str

    @field_validator("persona")
    @classmethod
    def _known(cls, value):
        if value not in prompts.PERSONAS:
            raise ValueError(f"persona must be one of {sorted(prompts.PERSONAS)}")
        return value


class Reply(_Text):
    text: str = Field(min_length=1, max_length=REPLY_MAX)


def cap_words(text: str, limit: int) -> str:
    """Cut text after `limit` words. The result is always a prefix of the input."""
    words = list(re.finditer(r"\S+", text))
    return text if len(words) <= limit else text[: words[limit - 1].end()]


def next_step(debate: dict) -> str:
    """What the debate is waiting for: objection | reply | verdict | done | safety."""
    if debate["status"] in ("done", "safety"):
        return debate["status"]
    agent = sum(1 for m in debate["messages"] if m["role"] == "agent")
    user = len(debate["messages"]) - agent
    if user >= prompts.ROUNDS:
        return "verdict"
    return "reply" if agent > user else "objection"


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def create_app(settings: Settings | None = None, llm=None) -> FastAPI:
    settings = settings or load_settings()
    db = open_database(settings.database)
    llm = llm or LLMClient(settings)
    model = ModelState(llm, settings.auto_pull)
    limiter = RateLimiter(settings.rate_limit_per_minute)
    busy: dict[str, float] = {}  # debates with an LLM call in flight -> start time

    @asynccontextmanager
    async def lifespan(app):
        async def run():
            await model.check_once()
            await model.watch()

        task = asyncio.create_task(run())
        yield
        task.cancel()
        if hasattr(llm, "close"):
            await llm.close()
        db.close()

    app = FastAPI(title="Devil's Advocate", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.model = model
    app.state.db = db

    def client_ip(request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if settings.trust_proxy and forwarded:
            return forwarded.split(",")[-1].strip()
        return request.client.host if request.client else "unknown"

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            wait = limiter.check(client_ip(request))
            if wait:
                return JSONResponse(
                    {"detail": "Too many requests, slow down."},
                    status_code=429,
                    headers={"Retry-After": str(int(wait) + 1)},
                )
        return await call_next(request)

    app.add_middleware(obs.RequestMiddleware)  # added last, so it wraps everything above

    def require_model():
        if not model.ready:
            raise HTTPException(503, "model_loading")

    def load(debate_id: str) -> dict:
        debate = db.get_debate(debate_id)
        if not debate:
            raise HTTPException(404, "debate not found")
        return debate

    def claim(debate_id: str):
        started = busy.get(debate_id)
        if started and time.monotonic() - started < settings.llm_timeout:
            raise HTTPException(409, "this debate is already waiting for the model")
        busy[debate_id] = time.monotonic()

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "model_ready": model.ready,
            "model_status": model.status,
            "model": settings.llm_model,
            "detail": model.detail,
        }

    @app.get("/metrics")
    async def metrics():
        obs.MODEL_READY.set(model.ready)
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/personas")
    async def personas():
        return [{"id": k, **v} for k, v in prompts.PERSONAS.items()]

    @app.post("/api/debates")
    async def create_debate(body: NewDebate):
        category = safety.screen(body.decision)
        if not category:
            require_model()
            if settings.safety_llm_check:
                with obs.llm_call("safety"):
                    answer = await llm.chat(
                        [{"role": "user", "content": prompts.SAFETY_CHECK.format(decision=body.decision)}],
                        max_tokens=3,
                        temperature=0,
                    )
                if answer.strip().upper().startswith("YES"):
                    category = "general"
        if category:
            # Nothing is stored: a decision like this does not belong in a public history.
            return {"id": None, "status": "safety", "safety_message": safety.message_for(category)}
        debate_id = db.create_debate(body.decision, body.persona)
        return {"id": debate_id, "status": "active", "safety_message": None}

    @app.get("/api/debates/{debate_id}")
    async def get_debate(debate_id: str):
        debate = load(debate_id)
        return {**debate, "next": next_step(debate)}

    @app.post("/api/debates/{debate_id}/objection")
    async def objection(debate_id: str):
        """Stream the agent's next objection as server-sent events."""
        require_model()
        debate = load(debate_id)
        if next_step(debate) != "objection":
            raise HTTPException(409, f"debate is waiting for: {next_step(debate)}")
        claim(debate_id)
        round_no = sum(1 for m in debate["messages"] if m["role"] == "agent") + 1
        messages = prompts.agent_messages(debate["persona"], debate["decision"], debate["messages"])

        async def stream():
            text = ""
            try:
                with obs.llm_call("objection"):
                    async for piece in llm.stream_chat(messages, max_tokens=170, temperature=0.8):
                        capped = cap_words(text + piece, prompts.MAX_OBJECTION_WORDS)
                        if capped != text:
                            yield sse({"type": "token", "text": capped[len(text) :]})
                        if len(capped) < len(text + piece):
                            text = capped
                            break
                        text = capped
                    text = text.strip()
                    if not text:
                        raise LLMError("the model returned an empty objection")
                db.add_message(debate_id, "agent", round_no, text)
                yield sse({"type": "done", "round": round_no, "text": text})
            except LLMError as exc:
                log.warning("objection failed: %s", exc)
                yield sse({"type": "error", "detail": "The model failed to answer. Try again."})
            finally:
                busy.pop(debate_id, None)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/debates/{debate_id}/reply")
    async def reply(debate_id: str, body: Reply):
        debate = load(debate_id)
        if next_step(debate) != "reply":
            raise HTTPException(409, f"debate is waiting for: {next_step(debate)}")
        category = safety.screen(body.text)
        if category:
            db.set_status(debate_id, "safety")
            return {"next": "safety", "safety_message": safety.message_for(category)}
        round_no = sum(1 for m in debate["messages"] if m["role"] == "user") + 1
        db.add_message(debate_id, "user", round_no, body.text)
        return {"next": "verdict" if round_no >= prompts.ROUNDS else "objection", "safety_message": None}

    @app.post("/api/debates/{debate_id}/verdict")
    async def verdict(debate_id: str):
        debate = load(debate_id)
        if debate["status"] == "done":
            return debate["verdict"]
        if next_step(debate) != "verdict":
            raise HTTPException(409, f"debate is waiting for: {next_step(debate)}")
        require_model()
        claim(debate_id)
        base = prompts.judge_messages(debate["persona"], debate["decision"], debate["messages"])

        async def ask(attempt, previous):
            messages = list(base)
            if attempt:
                messages += [
                    {"role": "assistant", "content": previous or ""},
                    {"role": "user", "content": prompts.JUDGE_RETRY},
                ]
            with obs.llm_call("judge"):
                return await llm.chat(messages, max_tokens=400, temperature=0.2, json_mode=True)

        def rejected(error):
            obs.JUDGE_JSON_FAILURES.inc()
            log.warning("judge JSON rejected: %s", error)

        try:
            result = await judge_with_retry(ask, on_failure=rejected)
        except JudgeError as exc:
            raise HTTPException(502, f"The judge could not produce a valid verdict. Try again. ({exc})")
        finally:
            busy.pop(debate_id, None)
        db.save_verdict(debate_id, result)
        obs.debate_completed()
        return result

    @app.get("/api/history")
    async def history():
        return db.history()

    @app.get("/api/leaderboard")
    async def leaderboard():
        return db.leaderboard()

    @app.exception_handler(LLMError)
    async def llm_error(request: Request, exc: LLMError):
        log.warning("LLM error: %s", exc)
        return JSONResponse({"detail": "The model failed to answer. Try again."}, status_code=502)

    @app.exception_handler(DatabaseError)
    async def database_error(request: Request, exc: DatabaseError):
        log.error("database error: %s", exc)
        return JSONResponse({"detail": "The database did not answer. Try again."}, status_code=500)

    @app.get("/")
    async def index():
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
