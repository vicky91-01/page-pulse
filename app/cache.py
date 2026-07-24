"""
Simple in-memory TTL cache.

Deliberately not Redis: this service is designed to demonstrate the *pattern*
(cache-aside, configurable window, explicit invalidation) cleanly. The
Task B architecture doc explains why this gets swapped for Redis at scale.
"""
import time
import asyncio
from typing import Any, Optional


class TTLCache:
    def __init__(self, ttl_seconds: int):
        self._ttl = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> Optional[Any]:
        async with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if time.monotonic() >= expires_at:
                del self._store[key]
                return None
            return value

    async def set(self, key: str, value: Any) -> None:
        async with self._lock:
            self._store[key] = (time.monotonic() + self._ttl, value)

    async def invalidate(self, key: str) -> None:
        async with self._lock:
            self._store.pop(key, None)

    def set_ttl(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds

    async def size(self) -> int:
        async with self._lock:
            return len(self._store)
