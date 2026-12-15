"""Judge JSON parsing and scoring logic. The LLM is mocked everywhere."""
import asyncio
import copy
import json

import pytest

from app.judge import JudgeError, compute_total, extract_json, judge_with_retry, parse_verdict, validate_verdict

from .conftest import GOOD_VERDICT


def verdict(**changes):
    data = copy.deepcopy(GOOD_VERDICT)
    data.update(changes)
    return data


# ---- extract_json ----
def test_extracts_plain_json():
    assert extract_json(json.dumps(GOOD_VERDICT)) == GOOD_VERDICT


def test_extracts_json_from_code_fence_and_chatter():
    text = "Sure! Here is the verdict:\n```json\n" + json.dumps(GOOD_VERDICT) + "\n```\nHope that helps."
    assert extract_json(text) == GOOD_VERDICT


@pytest.mark.parametrize("text", ["", "   ", "no json here", "{broken", '{"a": 1,}', "[1, 2]", None])
def test_rejects_non_json(text):
    with pytest.raises(JudgeError):
        extract_json(text)


# ---- validate_verdict ----
def test_valid_verdict_passes_unchanged():
    assert validate_verdict(verdict()) == GOOD_VERDICT


def test_total_is_recomputed_when_the_model_adds_wrong():
    assert validate_verdict(verdict(total=39))["total"] == 26


def test_total_is_filled_in_when_missing():
    data = verdict()
    del data["total"]
    assert validate_verdict(data)["total"] == 26


def test_numeric_strings_and_whole_floats_are_accepted():
    data = verdict(scores={"addressed_objections": "7", "evidence": 5.0, "logic": 6, "composure": 8})
    assert validate_verdict(data)["scores"] == GOOD_VERDICT["scores"]


@pytest.mark.parametrize("bad", [11, -1, 7.5, "8/10", "high", None, True, [7]])
def test_bad_score_values_are_rejected(bad):
    data = verdict()
    data["scores"]["logic"] = bad
    with pytest.raises(JudgeError):
        validate_verdict(data)


@pytest.mark.parametrize("key", ["addressed_objections", "evidence", "logic", "composure"])
def test_missing_score_is_rejected(key):
    data = verdict()
    del data["scores"][key]
    with pytest.raises(JudgeError):
        validate_verdict(data)


def test_missing_scores_object_is_rejected():
    with pytest.raises(JudgeError):
        validate_verdict(verdict(scores=None))


@pytest.mark.parametrize("key", ["weakest_moment", "verdict"])
@pytest.mark.parametrize("bad", [None, "", "  ", 5, "...", "one sentence", "One sentence."])
def test_bad_text_fields_are_rejected(key, bad):
    with pytest.raises(JudgeError):
        validate_verdict(verdict(**{key: bad}))


@pytest.mark.parametrize("key", ["strongest_moment", "unanswered_objection"])
@pytest.mark.parametrize("empty", [None, "", "  "])
def test_nothing_strong_or_nothing_unanswered_means_none(key, empty):
    assert validate_verdict(verdict(**{key: empty}))[key] == "None"


def test_extra_keys_are_dropped():
    assert "note" not in validate_verdict(verdict(note="x"))


# ---- scoring ----
def test_compute_total_bounds():
    assert compute_total(dict.fromkeys(GOOD_VERDICT["scores"], 0)) == 0
    assert compute_total(dict.fromkeys(GOOD_VERDICT["scores"], 10)) == 40
    assert compute_total(GOOD_VERDICT["scores"]) == 26


def test_parse_verdict_end_to_end():
    assert parse_verdict("```\n" + json.dumps(verdict(total=0)) + "\n```")["total"] == 26


# ---- retry ----
def run_judge(replies):
    calls, failures = [], []

    async def ask(attempt, previous):
        calls.append((attempt, previous))
        return replies[attempt]

    async def go():
        return await judge_with_retry(ask, on_failure=failures.append)

    return go, calls, failures


def test_first_reply_good_means_one_call():
    go, calls, failures = run_judge([json.dumps(GOOD_VERDICT)])
    assert asyncio.run(go()) == GOOD_VERDICT
    assert len(calls) == 1 and not failures


def test_malformed_reply_is_retried_once_with_the_bad_reply():
    go, calls, failures = run_judge(["I think they did well!", json.dumps(GOOD_VERDICT)])
    assert asyncio.run(go()) == GOOD_VERDICT
    assert calls == [(0, None), (1, "I think they did well!")]
    assert len(failures) == 1


def test_two_malformed_replies_give_up():
    go, calls, failures = run_judge(["nope", '{"scores": {}}', json.dumps(GOOD_VERDICT)])
    with pytest.raises(JudgeError):
        asyncio.run(go())
    assert len(calls) == 2 and len(failures) == 2
