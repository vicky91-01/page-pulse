"""
Central configuration for Page Pulse.
All tunables are environment-driven so ops can change behaviour without a code change.
"""
import os


class Settings:
    # How long a cached audit result is served before we refetch (seconds)
    CACHE_TTL_SECONDS: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))

    # Hard timeout for the outbound fetch to the target URL (seconds)
    FETCH_TIMEOUT_SECONDS: float = float(os.getenv("FETCH_TIMEOUT_SECONDS", "5.0"))

    # Max number of audits allowed to run concurrently across the whole process
    MAX_CONCURRENT_AUDITS: int = int(os.getenv("MAX_CONCURRENT_AUDITS", "20"))

    # Per-client rate limit: N requests per WINDOW seconds
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "30"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

    # Max response body size we will read from a target URL (bytes) -- avoids
    # a malicious/huge page exhausting memory
    MAX_BODY_BYTES: int = int(os.getenv("MAX_BODY_BYTES", str(2 * 1024 * 1024)))


settings = Settings()
