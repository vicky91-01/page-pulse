from typing import Optional
from pydantic import BaseModel, HttpUrl, field_validator


class AuditRequest(BaseModel):
    url: HttpUrl

    @field_validator("url")
    @classmethod
    def only_http_https(cls, v: HttpUrl) -> HttpUrl:
        if v.scheme not in ("http", "https"):
            raise ValueError("url must use http or https scheme")
        return v


class AuditResult(BaseModel):
    url: str
    status_code: int
    response_time_ms: int
    title: Optional[str] = None
    meta_description: Optional[str] = None
    html_size_bytes: int
    is_cached: bool
    fetched_at: str


class ErrorResponse(BaseModel):
    request_id: str
    error_code: str
    message: str
