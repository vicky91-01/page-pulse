"""
Per-client sliding-window rate limiter, in-memory.

Client identity = caller IP for this exercise (in production this would be an
API key -- see docs/tech_decisions.md).
"""
import time
import asyncio
from collections import deque


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque] = {}
        self._lock = asyncio.Lock()

    async def allow(self, client_id: str) -> tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        async with self._lock:
            q = self._hits.setdefault(client_id, deque())
            while q and now - q[0] > self.window_seconds:
                q.popleft()

            if len(q) >= self.max_requests:
                retry_after = int(self.window_seconds - (now - q[0])) + 1
                return False, retry_after

            q.append(now)
            return True, 0
