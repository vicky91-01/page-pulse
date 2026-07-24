# Page Pulse

A production-shaped URL audit service. Given a URL, it fetches the page and
reports status code, response time, title, meta description, and size —
with input validation, timeouts, caching, rate limiting, concurrency
control, and structured logging built in from day one rather than bolted on
later.

Built for the Digital Heroes SDE task kit (Task A). Task B's architecture
document for scaling this to 10k audits/day lives in `docs/architecture.md`.

## Why these choices (short version)

- **FastAPI + httpx**, both async — the workload is I/O-bound (waiting on
  other people's servers), so async concurrency buys a lot of headroom
  without extra processes.
- **In-memory TTL cache**, not Redis — this is a single-process demo; the
  cache-aside *pattern* is what's being shown, and it's a one-line swap to
  Redis when running more than one instance (see `docs/tech_decisions.md`).
- **Sliding-window rate limiter per client IP** — simple, no extra
  infrastructure, good enough at this scale; swaps to a Redis-backed token
  bucket keyed by API key at higher scale.

## Running locally

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then visit `http://localhost:8000` (landing page) or `http://localhost:8000/docs`
(interactive API contract).

## Running the tests

```bash
pytest -q
```

16 tests covering validation, caching (hit/miss/expiry), rate limiting,
upstream timeout/connection-error handling, and the HTTP layer end to end.
CI (`.github/workflows/ci.yml`) runs this suite on every push.

## Configuration

All tunables are environment variables (see `app/config.py`):

| Variable | Default | Meaning |
|---|---|---|
| `CACHE_TTL_SECONDS` | 300 | How long a cached audit is served before refetching |
| `FETCH_TIMEOUT_SECONDS` | 5.0 | Timeout for the outbound fetch to the target URL |
| `MAX_CONCURRENT_AUDITS` | 20 | Max audits running at once, process-wide |
| `RATE_LIMIT_REQUESTS` | 30 | Requests allowed per client per window |
| `RATE_LIMIT_WINDOW_SECONDS` | 60 | Rate limit window length |
| `MAX_BODY_BYTES` | 2 MB | Max response size read from a target page |

## API contract

### `POST /audit`

Request body:

```json
{ "url": "https://example.com" }
```

Success — `200 OK`:

```json
{
  "url": "https://example.com",
  "status_code": 200,
  "response_time_ms": 143,
  "title": "Example Domain",
  "meta_description": "An example page for testing.",
  "html_size_bytes": 1256,
  "is_cached": false,
  "fetched_at": "2026-07-25T10:00:00+00:00"
}
```

Error shape (used for every non-2xx response):

```json
{
  "request_id": "b3f1...",
  "error_code": "upstream_timeout",
  "message": "target URL did not respond in time"
}
```

| Status | error_code | When |
|---|---|---|
| 422 | `invalid_request` | Malformed or non-http(s) URL |
| 429 | `rate_limited` | Client exceeded its request quota (see `Retry-After` header) |
| 502 | `upstream_unreachable` | Could not connect to the target URL |
| 502 | `upstream_error` | Other HTTP-level failure fetching the target |
| 504 | `upstream_timeout` | Target URL did not respond within `FETCH_TIMEOUT_SECONDS` |
| 413 | `response_too_large` | Target response exceeded `MAX_BODY_BYTES` |

Every response — success or error — carries an `X-Request-ID` header, and
every log line for that request is tagged with the same ID, so a single
request can be traced end to end from a support ticket.

### `GET /health`

Returns `{"status": "ok", "cache_size": <int>}` — used for uptime checks.

## What I'd add next (out of scope for this exercise)

- Swap the in-memory cache/rate-limiter for Redis so multiple instances
  share state (see `docs/architecture.md`)
- API-key-based auth instead of IP-based client identity
- A `robots.txt`-aware fetch mode before auditing third-party sites at scale

## AI usage note

I used an AI assistant to scaffold the FastAPI structure — the middleware,
schemas, and error-handling pattern — and to draft the initial test suite.
I then reworked the ordering of rate-limiting vs. validation, rewrote the
cache and rate-limiter internals to fit my own reasoning about correctness,
and added extra tests for upstream failure cases (timeout, connection
errors) that the first draft was missing.
