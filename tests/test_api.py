"""API flow with the LLM mocked."""
import json

from app.main import cap_words

from .conftest import GOOD_VERDICT, FakeLLM, play


def test_health_reports_model_ready(make_client):
    body = make_client().get("/health").json()
    assert body["status"] == "ok" and body["model_ready"] is True and body["model"] == "fake"


def test_health_reports_loading_and_api_returns_503(make_client):
    client = make_client(FakeLLM(installed=False), LLM_AUTO_PULL="false")
    body = client.get("/health").json()
    assert body["model_ready"] is False and body["model_status"] == "loading"
    r = client.post("/api/debates", json={"decision": "Buy a boat", "persona": "parent"})
    assert r.status_code == 503 and r.json()["detail"] == "model_loading"


def test_missing_model_is_pulled_on_start(make_client):
    llm = FakeLLM(installed=False)
    assert make_client(llm).get("/health").json()["model_ready"] is True and llm.installed


def test_full_debate_and_verdict(make_client):
    llm = FakeLLM()
    client = make_client(llm)
    debate_id = play(client)
    r = client.post(f"/api/debates/{debate_id}/verdict")
    assert r.status_code == 200 and r.json() == GOOD_VERDICT
    assert len(llm.stream_calls) == 3 and len(llm.judge_calls) == 1
    debate = client.get(f"/api/debates/{debate_id}").json()
    assert debate["next"] == "done" and len(debate["messages"]) == 6
    assert client.get("/api/history").json()[0]["total"] == 26
    assert client.get("/api/leaderboard").json()[0]["id"] == debate_id
    # asking again returns the stored verdict without another judge call
    assert client.post(f"/api/debates/{debate_id}/verdict").json() == GOOD_VERDICT
    assert len(llm.judge_calls) == 1


def test_malformed_judge_json_is_retried_once(make_client):
    llm = FakeLLM(judge_replies=["The user did fine.", json.dumps({**GOOD_VERDICT, "total": 3})])
    client = make_client(llm)
    r = client.post(f"/api/debates/{play(client)}/verdict")
    assert r.status_code == 200 and r.json()["total"] == 26
    assert len(llm.judge_calls) == 2
    assert llm.judge_calls[1][-2]["content"] == "The user did fine."


def test_judge_failing_twice_returns_502_and_can_be_retried(make_client):
    llm = FakeLLM(judge_replies=["bad", "{}", json.dumps(GOOD_VERDICT)])
    client = make_client(llm)
    debate_id = play(client)
    assert client.post(f"/api/debates/{debate_id}/verdict").status_code == 502
    assert client.get("/api/history").json() == []
    assert client.post(f"/api/debates/{debate_id}/verdict").status_code == 200


def test_turn_order_is_enforced(make_client):
    client = make_client()
    debate_id = client.post("/api/debates", json={"decision": "Buy a boat", "persona": "lawyer"}).json()["id"]
    assert client.post(f"/api/debates/{debate_id}/reply", json={"text": "hi"}).status_code == 409
    assert client.post(f"/api/debates/{debate_id}/verdict").status_code == 409
    assert client.post(f"/api/debates/{debate_id}/objection").status_code == 200
    assert client.post(f"/api/debates/{debate_id}/objection").status_code == 409
    assert client.post("/api/debates/nope/objection").status_code == 404


def test_agent_sees_previous_turns_and_round_reminder(make_client):
    llm = FakeLLM()
    client = make_client(llm)
    play(client)
    third = llm.stream_calls[2]
    assert [m["role"] for m in third] == ["system", "user", "assistant", "user", "assistant", "user"]
    assert "Round 3 of 3" in third[-1]["content"] and "Skeptical Investor" in third[0]["content"]


def test_input_limits(make_client):
    client = make_client()
    post = lambda d, p="investor": client.post("/api/debates", json={"decision": d, "persona": p})  # noqa: E731
    assert post("x" * 501).status_code == 422
    assert post("   ").status_code == 422
    assert post("Buy a boat", "clown").status_code == 422
    assert post("x" * 500).status_code == 200
    debate_id = post("Buy a boat").json()["id"]
    client.post(f"/api/debates/{debate_id}/objection")
    assert client.post(f"/api/debates/{debate_id}/reply", json={"text": "y" * 1001}).status_code == 422
    assert client.post(f"/api/debates/{debate_id}/reply", json={"text": "y" * 1000}).status_code == 200


def test_unsafe_decision_gets_support_message_and_no_debate(make_client):
    llm = FakeLLM()
    client = make_client(llm)
    body = client.post("/api/debates", json={"decision": "I will stop taking my medication", "persona": "parent"}).json()
    assert body["status"] == "safety" and body["id"] is None and "doctor" in body["safety_message"]
    assert not llm.stream_calls and client.get("/api/history").json() == []


def test_llm_safety_check_can_stop_a_debate(make_client):
    client = make_client(FakeLLM(safety_answer="Yes."))
    body = client.post("/api/debates", json={"decision": "Something worded oddly", "persona": "parent"}).json()
    assert body["status"] == "safety" and body["id"] is None


def test_unsafe_reply_ends_the_debate(make_client):
    client = make_client()
    debate_id = client.post("/api/debates", json={"decision": "Buy a boat", "persona": "parent"}).json()["id"]
    client.post(f"/api/debates/{debate_id}/objection")
    body = client.post(f"/api/debates/{debate_id}/reply", json={"text": "Then I'll just kill myself"}).json()
    assert body["next"] == "safety" and body["safety_message"]
    assert client.post(f"/api/debates/{debate_id}/objection").status_code == 409


def test_rate_limit_per_ip(make_client):
    client = make_client(RATE_LIMIT_PER_MINUTE="3")
    codes = [client.get("/api/personas").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert client.get("/health").status_code == 200  # health is never limited


def test_objection_is_capped_at_80_words(make_client):
    class Rambler(FakeLLM):
        async def stream_chat(self, messages, max_tokens=300, temperature=0.7):
            for i in range(200):
                yield f"word{i} "

    client = make_client(Rambler())
    debate_id = client.post("/api/debates", json={"decision": "Buy a boat", "persona": "parent"}).json()["id"]
    r = client.post(f"/api/debates/{debate_id}/objection")
    events = [json.loads(p[5:]) for p in r.text.split("\n\n") if p.startswith("data:")]
    assert len(events[-1]["text"].split()) == 80
    assert "".join(e["text"] for e in events if e["type"] == "token").strip() == events[-1]["text"]


def test_cap_words_returns_a_prefix():
    assert cap_words("a b  c d", 2) == "a b"
    assert cap_words("a b", 5) == "a b"
