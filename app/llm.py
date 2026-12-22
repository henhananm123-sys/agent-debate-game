"""LLM access through an OpenAI-compatible API (Ollama by default, swappable by env)."""
import asyncio
import json
import logging

import httpx

from .observability import request_id

log = logging.getLogger("da.llm")


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, settings):
        self.base_url = settings.llm_base_url
        self.model = settings.llm_model
        headers = {"Authorization": f"Bearer {settings.llm_api_key}"} if settings.llm_api_key else {}
        self._http = httpx.AsyncClient(
            headers=headers,
            timeout=httpx.Timeout(settings.llm_timeout, connect=5),
            event_hooks={"request": [self._add_request_id]},
        )

    @staticmethod
    async def _add_request_id(request):
        """The AI gateway logs the same ID, so one debate can be followed through both services."""
        request.headers["X-Request-ID"] = request_id.get()

    async def close(self):
        await self._http.aclose()

    def _payload(self, messages, max_tokens, temperature, json_mode, stream):
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": stream,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def list_models(self) -> list[str]:
        r = await self._http.get(f"{self.base_url}/models", timeout=10)
        r.raise_for_status()
        return [m.get("id", "") for m in r.json().get("data", [])]

    async def has_model(self) -> bool:
        return any(m in (self.model, f"{self.model}:latest") for m in await self.list_models())

    async def pull_model(self, on_progress=None):
        """Ollama-specific: download the model. Other providers answer 404 and we report it."""
        root = self.base_url.removesuffix("/v1")
        async with self._http.stream(
            "POST", f"{root}/api/pull", json={"model": self.model, "stream": True}, timeout=None
        ) as r:
            if r.status_code != 200:
                raise LLMError(f"model {self.model!r} is missing and pull failed with HTTP {r.status_code}")
            async for line in r.aiter_lines():
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise LLMError(f"pull failed: {event['error']}")
                if on_progress:
                    on_progress(event)

    async def chat(self, messages, max_tokens=300, temperature=0.7, json_mode=False) -> str:
        try:
            r = await self._http.post(
                f"{self.base_url}/chat/completions",
                json=self._payload(messages, max_tokens, temperature, json_mode, False),
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"] or ""
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"LLM call failed: {exc!r}") from exc

    async def stream_chat(self, messages, max_tokens=300, temperature=0.7):
        """Yield text pieces as the model produces them."""
        try:
            async with self._http.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=self._payload(messages, max_tokens, temperature, False, True),
            ) as r:
                if r.status_code != 200:
                    raise LLMError(f"LLM returned HTTP {r.status_code}")
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    choices = json.loads(data).get("choices") or [{}]
                    piece = (choices[0].get("delta") or {}).get("content")
                    if piece:
                        yield piece
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError(f"LLM stream failed: {exc!r}") from exc


class ModelState:
    """Tracks whether the model is usable: loading -> ready (or error, then retried)."""

    def __init__(self, llm: LLMClient, auto_pull: bool = True):
        self.llm = llm
        self.auto_pull = auto_pull
        self.status = "loading"
        self.detail = "connecting to the model server"

    @property
    def ready(self) -> bool:
        return self.status == "ready"

    def _progress(self, event):
        total, done = event.get("total"), event.get("completed")
        pct = f" {done * 100 // total}%" if total and done is not None else ""
        self.detail = f"downloading {self.llm.model}: {event.get('status', '')}{pct}"

    async def check_once(self):
        """One pass: make sure the model exists (pull if allowed), warm it up, mark ready."""
        was_ready = self.ready
        try:
            if not await self.llm.has_model():
                self.status = "loading"
                if not self.auto_pull:
                    raise LLMError(f"model {self.llm.model!r} is not installed and LLM_AUTO_PULL is off")
                self.detail = f"downloading {self.llm.model}"
                log.info("model missing, pulling %s", self.llm.model)
                await self.llm.pull_model(self._progress)
            if not was_ready:
                self.detail = f"loading {self.llm.model} into memory"
                await self.llm.chat([{"role": "user", "content": "hi"}], max_tokens=1, temperature=0)
                log.info("model %s is ready", self.llm.model)
            self.status, self.detail = "ready", ""
        except Exception as exc:  # keep retrying: the model server may still be starting
            self.status = "error" if was_ready else "loading"
            self.detail = self.detail if isinstance(exc, httpx.ConnectError) else str(exc)[:200]
            log.warning("model not ready: %r", exc)

    async def watch(self, interval_ready=30, interval_waiting=3):
        while True:
            await asyncio.sleep(interval_ready if self.ready else interval_waiting)
            await self.check_once()
