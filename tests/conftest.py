import json

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app

GOOD_VERDICT = {
    "scores": {"addressed_objections": 7, "evidence": 5, "logic": 6, "composure": 8},
    "total": 26,
    "strongest_moment": "Naming the six months of savings.",
    "weakest_moment": "No answer on what happens if sales are slow.",
    "unanswered_objection": "The lease risk.",
    "verdict": "A decent defense that leaned on optimism more than numbers.",
}


class FakeLLM:
    """Stands in for LLMClient. judge_replies are returned in order by JSON-mode calls."""

    model = "fake"

    def __init__(self, judge_replies=None, safety_answer="NO", installed=True):
        self.judge_replies = list(judge_replies or [json.dumps(GOOD_VERDICT)])
        self.safety_answer = safety_answer
        self.installed = installed
        self.judge_calls = []
        self.stream_calls = []

    async def has_model(self):
        return self.installed

    async def pull_model(self, on_progress=None):
        self.installed = True

    async def chat(self, messages, max_tokens=300, temperature=0.7, json_mode=False):
        if json_mode:
            self.judge_calls.append(messages)
            return self.judge_replies.pop(0)
        if "YES or NO" in messages[-1]["content"]:
            return self.safety_answer
        return "ok"

    async def stream_chat(self, messages, max_tokens=300, temperature=0.7):
        self.stream_calls.append(messages)
        for word in f"Objection number {len(self.stream_calls)} about your plan.".split():
            yield word + " "


@pytest.fixture
def make_client(tmp_path):
    clients = []

    def make(llm=None, **env):
        settings = load_settings({"DB_PATH": str(tmp_path / "t.db"), "LLM_MODEL": "fake", **env})
        client = TestClient(create_app(settings, llm=llm or FakeLLM()))
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


def play(client, replies=("I have savings.", "I did market research.", "I can go back to my job.")):
    """Play a debate up to the point where the verdict is due. Returns the debate id."""
    r = client.post("/api/debates", json={"decision": "Quit my job to open a bakery", "persona": "investor"})
    assert r.status_code == 200, r.text
    debate_id = r.json()["id"]
    for i, text in enumerate(replies, 1):
        r = client.post(f"/api/debates/{debate_id}/objection")
        assert r.status_code == 200, r.text
        events = [json.loads(line[5:]) for line in r.text.split("\n\n") if line.startswith("data:")]
        assert events[-1]["type"] == "done" and events[-1]["round"] == i
        r = client.post(f"/api/debates/{debate_id}/reply", json={"text": text})
        assert r.status_code == 200, r.text
    return debate_id
