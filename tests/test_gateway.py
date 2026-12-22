import asyncio
import json

import httpx
import pytest

from app.config import ConfigError, load_gateway_settings
from app.gateway import create_gateway

ENV = {"LLM_BASE_URL": "http://ai/v1"}
QUESTION = {"model": "m", "messages": [], "stream": True}


class FakeAI:
    """Counts how many questions run at the same time. Each answer waits until `open` is set."""

    def __init__(self):
        self.now = self.most = self.calls = 0
        self.open = asyncio.Event()
        self.headers = None

    async def __call__(self, request):
        self.headers = request.headers
        if request.url.path == "/v1/models":

            async def models():
                yield json.dumps({"data": [{"id": "m"}]}).encode()

            return httpx.Response(200, content=models(), headers={"content-type": "application/json"})

        async def words():
            self.calls += 1
            self.now += 1
            self.most = max(self.most, self.now)
            try:
                yield b"data: one\n\n"
                await self.open.wait()
                yield b"data: [DONE]\n\n"
            finally:
                self.now -= 1

        return httpx.Response(200, content=words(), headers={"content-type": "text/event-stream"})


def run(test, **env):
    async def main():
        ai = FakeAI()
        gateway = create_gateway(load_gateway_settings({**ENV, **env}), transport=httpx.MockTransport(ai))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(gateway), base_url="http://gateway") as client:
            await asyncio.wait_for(test(client, ai, gateway.state.line), 10)

    asyncio.run(main())


async def until(condition):
    while not condition():
        await asyncio.sleep(0.01)


def test_questions_run_one_by_one_and_a_full_queue_refuses():
    async def test(client, ai, line):
        first = [asyncio.create_task(client.post("/v1/chat/completions", json=QUESTION)) for _ in range(3)]
        await until(lambda: ai.now == 1 and line.waiting == 2)
        assert (await client.get("/health")).json() == {"status": "ok", "running": 1, "waiting": 2}
        refused = await client.post("/v1/chat/completions", json=QUESTION)
        assert refused.status_code == 503 and refused.headers["retry-after"]
        ai.open.set()
        answers = await asyncio.gather(*first)
        assert [a.text for a in answers] == ["data: one\n\ndata: [DONE]\n\n"] * 3
        assert ai.most == 1 and ai.calls == 3
        assert line.running == line.waiting == 0

    run(test, GATEWAY_MAX_WAITING="2")


def test_only_the_gateway_adds_the_key():
    async def test(client, ai, line):
        assert (await client.get("/v1/models")).json()["data"][0]["id"] == "m"
        assert ai.headers["authorization"] == "Bearer secret"

    run(test, LLM_API_KEY="secret")


def test_a_dead_model_gives_502_and_frees_the_slot():
    def dead(request):
        raise httpx.ConnectError("no route")

    async def main():
        gateway = create_gateway(load_gateway_settings(ENV), transport=httpx.MockTransport(dead))
        transport = httpx.ASGITransport(gateway)
        async with httpx.AsyncClient(transport=transport, base_url="http://gateway") as client:
            for _ in range(2):  # the second one would hang if the first had kept its slot
                r = await asyncio.wait_for(client.post("/v1/chat/completions", json=QUESTION), 10)
                assert r.status_code == 502, json.dumps(r.json())
        assert gateway.state.line.running == 0

    asyncio.run(main())


@pytest.mark.parametrize("bad", [{"LLM_BASE_URL": ""}, {**ENV, "GATEWAY_PARALLEL": "0"}, {**ENV, "GATEWAY_MAX_WAITING": "x"}])
def test_bad_settings_are_refused(bad):
    with pytest.raises(ConfigError):
        load_gateway_settings(bad)
