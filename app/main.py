import asyncio
import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse
from pydantic import ValidationError

from .config import settings
from .schemas import AuditRequest, AuditResult, ErrorResponse
from .cache import TTLCache
from .rate_limiter import RateLimiter
from .audit import run_audit, AuditError
from .logging_config import configure_logging, log_with_context

app = FastAPI(title="Page Pulse", version="1.0.0")

logger = configure_logging()
cache = TTLCache(ttl_seconds=settings.CACHE_TTL_SECONDS)
rate_limiter = RateLimiter(
    max_requests=settings.RATE_LIMIT_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
)
_audit_semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_AUDITS)


def _error(request_id: str, code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(request_id=request_id, error_code=code, message=message).model_dump(),
    )


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <html>
      <head><title>Page Pulse</title></head>
      <body style="font-family: sans-serif; max-width: 640px; margin: 60px auto;">
        <h2>Page Pulse</h2>
        <p>A small, production-shaped URL audit API. POST a URL to <code>/audit</code>
           and get back status code, response time, title, meta description, and size.</p>
        <p>See <a href="/docs">/docs</a> for the interactive API contract.</p>
        <footer style="margin-top: 40px; font-size: 0.85em; color: #555;">
          Built for Digital Heroes Training Task &mdash;
          <a href="https://digitalheroesco.com">digitalheroesco.com</a>
        </footer>
      </body>
    </html>
    """


@app.get("/health")
async def health():
    return {"status": "ok", "cache_size": await cache.size()}


@app.post("/audit", response_model=AuditResult)
async def audit_url(payload: dict, request: Request):
    request_id = request.state.request_id
    client_id = request.client.host if request.client else "unknown"

    # --- rate limiting (checked before validation: reject cheaply, protect
    #     the service from abuse regardless of payload shape) ---
    allowed, retry_after = await rate_limiter.allow(client_id)
    if not allowed:
        log_with_context(logger, logging.WARNING, "rate_limited", request_id, client=client_id)
        resp = _error(request_id, "rate_limited", "too many requests, slow down", 429)
        resp.headers["Retry-After"] = str(retry_after)
        return resp

    # --- validation ---
    try:
        parsed = AuditRequest.model_validate(payload)
    except ValidationError as e:
        log_with_context(logger, logging.WARNING, "validation_failed", request_id, client=client_id)
        return _error(request_id, "invalid_request", str(e.errors()[0]["msg"]), 422)

    url = str(parsed.url)

    # --- cache check ---
    cached = await cache.get(url)
    if cached is not None:
        log_with_context(logger, logging.INFO, "cache_hit", request_id, url=url)
        return AuditResult(**cached, is_cached=True)

    # --- concurrency limit + fetch ---
    if _audit_semaphore.locked() and _audit_semaphore._value == 0:
        log_with_context(logger, logging.WARNING, "concurrency_limit_reached", request_id, url=url)
    async with _audit_semaphore:
        try:
            result = await run_audit(url)
        except AuditError as e:
            log_with_context(
                logger, logging.ERROR, "audit_failed", request_id,
                url=url, error_code=e.error_code,
            )
            status_map = {
                "upstream_timeout": 504,
                "upstream_unreachable": 502,
                "upstream_error": 502,
                "response_too_large": 413,
            }
            return _error(request_id, e.error_code, e.message, status_map.get(e.error_code, 502))

    await cache.set(url, result)
    log_with_context(logger, logging.INFO, "audit_completed", request_id, url=url,
                      status_code=result["status_code"], response_time_ms=result["response_time_ms"])
    return AuditResult(**result, is_cached=False)
