from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator


class Document(BaseModel):
    id: str
    source: str
    title: str
    text: str
    published_at: str | None = None
    observed_at: str
    ingested_at: str
    content_hash: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestURL(BaseModel):
    url: str
    source: str | None = None


class AnalyzeRequest(BaseModel):
    limit: int = Field(default=1000, ge=1, le=10000)


class ForecastRequest(BaseModel):
    counts: list[float] = Field(min_length=7, max_length=240)
    min_train: int = Field(default=6, ge=3, le=120)


class ScenarioRequest(BaseModel):
    counts: list[float] = Field(min_length=9, max_length=240)
    horizon: int = Field(default=3, ge=1, le=6)
    draws: int = Field(default=500, ge=100, le=2000)


class SourceCreate(BaseModel):
    url: str
    name: str = Field(min_length=1, max_length=200)
    interval_seconds: int = Field(default=900, ge=300, le=86400)

    @field_validator("url")
    @classmethod
    def public_url_syntax(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("A public HTTP(S) URL is required")
        return value
