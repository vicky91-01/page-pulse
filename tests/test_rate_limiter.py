import pytest

from app.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_allows_up_to_limit():
    rl = RateLimiter(max_requests=3, window_seconds=60)
    for _ in range(3):
        allowed, _ = await rl.allow("client-a")
        assert allowed


@pytest.mark.asyncio
async def test_blocks_after_limit():
    rl = RateLimiter(max_requests=2, window_seconds=60)
    await rl.allow("client-a")
    await rl.allow("client-a")
    allowed, retry_after = await rl.allow("client-a")
    assert not allowed
    assert retry_after > 0


@pytest.mark.asyncio
async def test_clients_are_isolated():
    rl = RateLimiter(max_requests=1, window_seconds=60)
    allowed_a, _ = await rl.allow("client-a")
    allowed_b, _ = await rl.allow("client-b")
    assert allowed_a
    assert allowed_b
