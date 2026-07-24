import pytest
import respx
import httpx
from fastapi.testclient import TestClient

from app.main import app, cache, rate_limiter

client = TestClient(app)

SAMPLE_HTML = b"""
<html><head>
<title>Example Domain</title>
<meta name="description" content="An example page for testing.">
</head><body>hello</body></html>
"""


@pytest.fixture(autouse=True)
async def reset_state():
    # Each test gets a clean cache/rate-limiter so tests don't leak into each other
    cache._store.clear()
    rate_limiter._hits.clear()
    yield


def test_rejects_invalid_url():
    resp = client.post("/audit", json={"url": "not-a-url"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error_code"] == "invalid_request"
    assert "request_id" in body


def test_rejects_non_http_scheme():
    resp = client.post("/audit", json={"url": "ftp://example.com"})
    assert resp.status_code == 422


@respx.mock
def test_successful_audit_returns_parsed_fields():
    respx.get("https://example.com").mock(
        return_value=httpx.Response(200, content=SAMPLE_HTML)
    )
    resp = client.post("/audit", json={"url": "https://example.com"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status_code"] == 200
    assert body["title"] == "Example Domain"
    assert body["meta_description"] == "An example page for testing."
    assert body["is_cached"] is False


@respx.mock
def test_second_call_within_ttl_is_served_from_cache():
    route = respx.get("https://example.com").mock(
        return_value=httpx.Response(200, content=SAMPLE_HTML)
    )
    client.post("/audit", json={"url": "https://example.com"})
    resp = client.post("/audit", json={"url": "https://example.com"})
    assert resp.json()["is_cached"] is True
    assert route.call_count == 1  # second call did NOT hit the network


@respx.mock
def test_upstream_timeout_maps_to_504():
    respx.get("https://slow.example.com").mock(side_effect=httpx.TimeoutException("timeout"))
    resp = client.post("/audit", json={"url": "https://slow.example.com"})
    assert resp.status_code == 504
    assert resp.json()["error_code"] == "upstream_timeout"


@respx.mock
def test_upstream_unreachable_maps_to_502():
    respx.get("https://down.example.com").mock(side_effect=httpx.ConnectError("refused"))
    resp = client.post("/audit", json={"url": "https://down.example.com"})
    assert resp.status_code == 502
    assert resp.json()["error_code"] == "upstream_unreachable"


@respx.mock
def test_rate_limit_returns_429_with_retry_after():
    respx.get("https://example.com").mock(return_value=httpx.Response(200, content=SAMPLE_HTML))
    rate_limiter.max_requests = 1
    client.post("/audit", json={"url": "https://example.com"})  # consumes the 1 allowed slot
    resp = client.post("/audit", json={"url": "https://example.com"})  # should now be blocked
    rate_limiter.max_requests = 30  # restore default for other tests
    assert resp.status_code == 429
    assert resp.json()["error_code"] == "rate_limited"
    assert "retry-after" in resp.headers


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_response_includes_request_id_header():
    resp = client.get("/health")
    assert "x-request-id" in resp.headers
