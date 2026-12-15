#!/usr/bin/env python3
"""Play one full debate through the HTTP API and check the verdict. Standard library only.

    python scripts/play_debate.py --base-url http://localhost:8000

Exit code 0 only if three objections streamed and the verdict JSON has the required shape.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

REPLIES = [
    "I have twelve months of living costs saved and a signed lease below market rate, so I can survive a slow first year.",
    "I ran a market stall for two years and sold out most weekends, so the demand is measured, not guessed.",
    "If it fails I return to my trade with new management experience. The downside is capped and I accept it.",
]
SCORES = ("addressed_objections", "evidence", "logic", "composure")
TEXTS = ("strongest_moment", "weakest_moment", "unanswered_objection", "verdict")


def call(base, path, body=None, method=None, timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method or ("POST" if data else "GET"))
    req.add_header("Content-Type", "application/json")
    return urllib.request.urlopen(req, timeout=timeout)


def wait_ready(base, timeout):
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            health = json.load(call(base, "/health", timeout=5))
            if health["model_ready"]:
                return health
            status = f"model {health['model_status']}: {health['detail']}"
        except (urllib.error.URLError, OSError) as exc:
            status = f"app not reachable: {exc}"
        if status != last:
            print("waiting:", status, flush=True)
            last = status
        time.sleep(3)
    sys.exit(f"FAIL: model not ready after {timeout}s ({last})")


def check_verdict(v):
    assert set(v) == {"scores", "total", *TEXTS}, f"unexpected keys: {sorted(v)}"
    assert set(v["scores"]) == set(SCORES), f"unexpected scores: {sorted(v['scores'])}"
    for key in SCORES:
        assert isinstance(v["scores"][key], int) and 0 <= v["scores"][key] <= 10, f"bad score {key}"
    assert v["total"] == sum(v["scores"].values()) and 0 <= v["total"] <= 40, "total is not the sum"
    for key in TEXTS:
        assert isinstance(v[key], str) and v[key], f"empty {key}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--decision", default="I'm going to quit my job to open a bakery.")
    ap.add_argument("--persona", default="investor", choices=["investor", "parent", "lawyer"])
    ap.add_argument("--wait", type=int, default=120, help="seconds to wait for the model")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")

    health = wait_ready(base, args.wait)
    print("health:", json.dumps(health))
    started = time.time()
    debate = json.load(call(base, "/api/debates", {"decision": args.decision, "persona": args.persona}))
    assert debate["status"] == "active", f"debate not started: {debate}"
    print(f"\nDECISION: {args.decision}\n")

    for round_no, reply in enumerate(REPLIES, 1):
        tokens, final, t0 = 0, None, time.time()
        print(f"[{args.persona} round {round_no}] ", end="", flush=True)
        for raw in call(base, f"/api/debates/{debate['id']}/objection", method="POST"):
            line = raw.decode().strip()
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:])
            if event["type"] == "token":
                tokens += 1
                print(event["text"], end="", flush=True)
            elif event["type"] == "done":
                final = event["text"]
            elif event["type"] == "error":
                sys.exit(f"\nFAIL: stream error: {event['detail']}")
        assert final, "stream ended without a done event"
        words = len(final.split())
        assert words <= 80, f"objection has {words} words"
        print(f"\n  ({words} words, {tokens} stream events, {time.time() - t0:.1f}s)")
        print(f"[you round {round_no}] {reply}\n")
        json.load(call(base, f"/api/debates/{debate['id']}/reply", {"text": reply}))

    t0 = time.time()
    raw = call(base, f"/api/debates/{debate['id']}/verdict", method="POST").read().decode()
    verdict = json.loads(raw)  # must parse
    check_verdict(verdict)
    print(f"VERDICT ({time.time() - t0:.1f}s):\n{json.dumps(verdict, indent=2)}")

    board = json.load(call(base, "/api/leaderboard"))
    assert any(row["id"] == debate["id"] for row in json.load(call(base, "/api/history"))), "debate not in history"
    assert len(board) <= 10 and board == sorted(board, key=lambda r: -r["total"]), "leaderboard not sorted"
    print(f"\nOK: full debate in {time.time() - started:.1f}s, verdict JSON valid, total {verdict['total']}/40")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        sys.exit(f"FAIL: {exc}")
    except urllib.error.HTTPError as exc:
        sys.exit(f"FAIL: HTTP {exc.code}: {exc.read().decode()[:300]}")
