"""Judge verdict parsing, validation and scoring. No I/O here, so it is easy to test."""
import json
import re

SCORE_KEYS = ("addressed_objections", "evidence", "logic", "composure")
TEXT_KEYS = ("strongest_moment", "weakest_moment", "unanswered_objection", "verdict")
# A bad defense may have no strong moment; a good one may leave nothing unanswered.
MAY_BE_NONE = ("strongest_moment", "unanswered_objection")
PLACEHOLDERS = ("", "one sentence", "string", "text")  # the model copied the format instead of judging
MAX_SCORE = 10
MAX_ATTEMPTS = 2  # first try plus one retry


class JudgeError(ValueError):
    """The judge reply is not usable JSON in the required shape."""


def extract_json(text: str) -> dict:
    """Pull the JSON object out of a model reply (tolerates code fences and chatter)."""
    if not isinstance(text, str) or not text.strip():
        raise JudgeError("empty reply")
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise JudgeError("no JSON object found")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise JudgeError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise JudgeError("JSON is not an object")
    return data


def _score(value, key: str) -> int:
    if isinstance(value, bool):
        raise JudgeError(f"score {key} is not a number")
    if isinstance(value, str) and re.fullmatch(r"\s*\d+\s*", value):
        value = int(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        raise JudgeError(f"score {key} is not an integer")
    if not 0 <= value <= MAX_SCORE:
        raise JudgeError(f"score {key}={value} is outside 0-{MAX_SCORE}")
    return value


def compute_total(scores: dict) -> int:
    """Total is always the sum of the four scores (0-40)."""
    return sum(scores[k] for k in SCORE_KEYS)


def validate_verdict(data: dict) -> dict:
    """Return a clean verdict or raise JudgeError.

    The total is recomputed from the scores: small models often get the sum wrong,
    and a wrong sum should not cost a retry or put a false number on the leaderboard.
    """
    scores = data.get("scores")
    if not isinstance(scores, dict):
        raise JudgeError("missing scores object")
    clean_scores = {}
    for key in SCORE_KEYS:
        if key not in scores:
            raise JudgeError(f"missing score {key}")
        clean_scores[key] = _score(scores[key], key)
    out = {"scores": clean_scores, "total": compute_total(clean_scores)}
    for key in TEXT_KEYS:
        value = data.get(key)
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise JudgeError(f"text field {key} is not a string")
        value = value.strip()
        if not value and key in MAY_BE_NONE:
            value = "None"
        if not value or value.lower().strip(".") in PLACEHOLDERS:
            raise JudgeError(f"text field {key} is missing or only a placeholder")
        out[key] = value[:600]
    return out


def parse_verdict(text: str) -> dict:
    return validate_verdict(extract_json(text))


async def judge_with_retry(ask, on_failure=None) -> dict:
    """ask(attempt, previous_reply) -> reply text. Retries once on a malformed reply."""
    previous = None
    error = None
    for attempt in range(MAX_ATTEMPTS):
        previous = await ask(attempt, previous)
        try:
            return parse_verdict(previous)
        except JudgeError as exc:
            error = exc
            if on_failure:
                on_failure(exc)
    raise JudgeError(f"judge returned malformed JSON {MAX_ATTEMPTS} times: {error}")
