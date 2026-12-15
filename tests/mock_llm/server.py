"""Tiny OpenAI-compatible fake LLM for smoke and load tests. Standard library only.

Env: MOCK_MODEL (default "mock"), MOCK_TOKEN_DELAY_MS (default 0),
MOCK_FIRST_JUDGE_MALFORMED=1 makes the first judge reply invalid to exercise the retry.
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = os.environ.get("MOCK_MODEL", "mock")
DELAY = int(os.environ.get("MOCK_TOKEN_DELAY_MS", "0")) / 1000
OBJECTION = (
    "You are betting your income on a guess. Most new businesses in this field close within "
    "three years, and you have shown no numbers that say you will be different."
)
VERDICT = {
    "scores": {"addressed_objections": 6, "evidence": 4, "logic": 7, "composure": 8},
    "total": 99,  # wrong on purpose: the app must recompute it
    "strongest_moment": "Pointing to a concrete fallback plan.",
    "weakest_moment": "Offering no figures on costs.",
    "unanswered_objection": "The failure rate of new businesses.",
    "verdict": "A calm defense that needed more evidence.",
}
state = {"judge_calls": 0, "malformed_left": int(os.environ.get("MOCK_FIRST_JUDGE_MALFORMED", "0"))}
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _json(self, body, status=200):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/v1/models":
            return self._json({"object": "list", "data": [{"id": MODEL, "object": "model"}]})
        if self.path == "/api/tags":
            return self._json({"models": [{"name": MODEL}]})
        if self.path == "/stats":
            return self._json(state)
        self._json({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/api/pull":
            return self._json({"status": "success"})
        if self.path != "/v1/chat/completions":
            return self._json({"error": "not found"}, 404)
        last = body["messages"][-1]["content"]
        if body.get("response_format"):
            with lock:
                state["judge_calls"] += 1
                malformed = state["malformed_left"] > 0
                state["malformed_left"] -= malformed
            time.sleep(DELAY * 40)
            content = "Here is my verdict: they did okay." if malformed else json.dumps(VERDICT)
        elif "YES or NO" in last:
            content = "NO"
        else:
            content = OBJECTION
        if not body.get("stream"):
            return self._json({"choices": [{"message": {"role": "assistant", "content": content}}]})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Connection", "close")
        self.end_headers()
        for word in content.split(" "):
            chunk = {"choices": [{"delta": {"content": word + " "}}]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.flush()
            time.sleep(DELAY)
        self.wfile.write(b"data: [DONE]\n\n")
        self.close_connection = True


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "11434"))
    print(f"mock LLM serving model {MODEL!r} on :{port}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
