import asyncio
import pytest

from app.cache import TTLCache


@pytest.mark.asyncio
async def test_cache_set_and_get():
    cache = TTLCache(ttl_seconds=1)
    await cache.set("k", {"v": 1})
    assert await cache.get("k") == {"v": 1}


@pytest.mark.asyncio
async def test_cache_expires_after_ttl():
    cache = TTLCache(ttl_seconds=0)
    await cache.set("k", {"v": 1})
    await asyncio.sleep(0.05)
    assert await cache.get("k") is None


@pytest.mark.asyncio
async def test_cache_miss_returns_none():
    cache = TTLCache(ttl_seconds=10)
    assert await cache.get("missing") is None


@pytest.mark.asyncio
async def test_cache_invalidate():
    cache = TTLCache(ttl_seconds=10)
    await cache.set("k", {"v": 1})
    await cache.invalidate("k")
    assert await cache.get("k") is None
