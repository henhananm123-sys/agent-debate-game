"""Simple per-IP sliding-window rate limit, in memory (one app container, so no shared store)."""
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window: float = 60.0, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> float:
        """Record a hit. Returns 0 if allowed, else seconds to wait."""
        now = self.clock()
        hits = self._hits[key]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return max(0.1, hits[0] + self.window - now)
        hits.append(now)
        if len(self._hits) > 10000:  # keep memory bounded
            for k in [k for k, v in self._hits.items() if not v]:
                del self._hits[k]
        return 0.0
