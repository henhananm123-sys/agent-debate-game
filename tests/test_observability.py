import json
import logging
from pathlib import Path

import pytest

from app.observability import JsonFormatter, request_id

from .conftest import GOOD_VERDICT, FakeLLM, play

SOURCE = (Path(__file__).parent.parent / "app" / "observability.py").read_text(encoding="utf-8")


def needs_task(number):
    """Skip a test while its team task is still open; it switches itself on when the TODO line is gone."""
    marker = f"TODO(member3-task{number})"
    return pytest.mark.skipif(marker in SOURCE, reason=f"{marker} is still open")


def metric(client, name):
    """Current value of one exact series from /metrics (0 if absent)."""
    for line in client.get("/metrics").text.splitlines():
        if line.startswith(name + " "):
            return float(line.split()[-1])
    return 0.0


@needs_task(6)
def test_log_lines_are_json_with_a_request_id():
    record = logging.LogRecord("da.x", logging.INFO, __file__, 1, 'say "%s"', ("hi",), None)
    record.fields = {"status": 200}
    assert json.loads(JsonFormatter().format(record))["request_id"] == "-"
    token = request_id.set("abc")
    line = json.loads(JsonFormatter().format(record))
    request_id.reset(token)
    assert line["request_id"] == "abc" and line["message"] == 'say "hi"' and line["status"] == 200


def test_request_id_is_returned_and_unsafe_ones_are_replaced(make_client):
    client = make_client()
    assert client.get("/health", headers={"X-Request-ID": "trace-1"}).headers["x-request-id"] == "trace-1"
    bad = client.get("/health", headers={"X-Request-ID": 'x" injected'}).headers["x-request-id"]
    assert bad != 'x" injected' and len(bad) == 16
    assert client.get("/health").headers["x-request-id"] != client.get("/health").headers["x-request-id"]


def test_warning_inside_a_streamed_request_carries_its_id(make_client, caplog):
    class Broken(FakeLLM):
        async def stream_chat(self, messages, max_tokens=300, temperature=0.7):
            from app.llm import LLMError

            yield "Half an "
            raise LLMError("boom")

    seen = []
    handler = logging.Handler()
    handler.emit = lambda record: seen.append((record.getMessage(), request_id.get()))
    logging.getLogger("da").addHandler(handler)
    client = make_client(Broken())
    debate_id = client.post("/api/debates", json={"decision": "Buy a boat", "persona": "parent"}).json()["id"]
    before = metric(client, 'da_llm_errors_total{kind="objection"}')
    r = client.post(f"/api/debates/{debate_id}/objection", headers={"X-Request-ID": "stream-7"})
    logging.getLogger("da").removeHandler(handler)
    assert '"type": "error"' in r.text
    assert ("objection failed: boom", "stream-7") in seen
    assert metric(client, 'da_llm_errors_total{kind="objection"}') == before + 1


def test_metrics_count_judge_failures_and_llm_time(make_client):
    client = make_client(FakeLLM(judge_replies=["not json", json.dumps(GOOD_VERDICT)]))
    names = {
        "da_judge_json_failures_total": 1,
        'da_llm_response_seconds_count{kind="objection"}': 3,
        'da_llm_response_seconds_count{kind="judge"}': 2,
        'da_http_requests_total{method="POST",path="/api/debates/{debate_id}/objection",status="200"}': 3,
        'da_http_request_duration_seconds_count{path="/api/debates/{debate_id}/verdict"}': 1,
    }
    before = {n: metric(client, n) for n in names}
    debate_id = play(client)
    client.post(f"/api/debates/{debate_id}/verdict")
    assert {n: metric(client, n) - before[n] for n in names} == names
    assert metric(client, "da_model_ready") == 1
    assert debate_id not in client.get("/metrics").text  # no per-debate series


def test_model_ready_metric_is_zero_while_loading(make_client):
    assert metric(make_client(FakeLLM(installed=False), LLM_AUTO_PULL="false"), "da_model_ready") == 0


@needs_task(7)
def test_metrics_count_completed_debates(make_client):
    client = make_client()
    before = metric(client, "da_debates_completed_total")
    debate_id = play(client)
    assert metric(client, "da_debates_completed_total") == before  # not finished without a verdict
    for _ in range(2):  # asking again returns the stored verdict and must not count twice
        client.post(f"/api/debates/{debate_id}/verdict")
    assert metric(client, "da_debates_completed_total") == before + 1
