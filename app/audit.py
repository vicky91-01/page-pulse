import re
import time
from datetime import datetime, timezone

import httpx

from .config import settings

_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)


class AuditError(Exception):
    """Raised for any failure that should map to a structured error response."""

    def __init__(self, error_code: str, message: str):
        self.error_code = error_code
        self.message = message
        super().__init__(message)


async def run_audit(url: str) -> dict:
    """Fetch `url` and return a raw audit dict (no cache/request-id concerns)."""
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            timeout=settings.FETCH_TIMEOUT_SECONDS,
            follow_redirects=True,
        ) as client:
            async with client.stream("GET", url) as resp:
                body = b""
                async for chunk in resp.aiter_bytes():
                    body += chunk
                    if len(body) > settings.MAX_BODY_BYTES:
                        raise AuditError(
                            "response_too_large",
                            f"target response exceeded {settings.MAX_BODY_BYTES} bytes",
                        )
                status_code = resp.status_code
    except httpx.TimeoutException:
        raise AuditError("upstream_timeout", "target URL did not respond in time")
    except httpx.ConnectError:
        raise AuditError("upstream_unreachable", "could not connect to target URL")
    except AuditError:
        raise
    except httpx.HTTPError as e:
        raise AuditError("upstream_error", f"error fetching target URL: {e}")

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    text = body.decode("utf-8", errors="replace")

    title_match = _TITLE_RE.search(text)
    meta_match = _META_DESC_RE.search(text)

    return {
        "url": url,
        "status_code": status_code,
        "response_time_ms": elapsed_ms,
        "title": title_match.group(1).strip() if title_match else None,
        "meta_description": meta_match.group(1).strip() if meta_match else None,
        "html_size_bytes": len(body),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
