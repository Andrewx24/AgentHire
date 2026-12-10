from __future__ import annotations

from pydantic import BaseModel, Field

from agenthire.models import Profile


class SourceResult(BaseModel):
    candidates: list[Profile] = Field(default_factory=list)
    status: str
    message: str
    query: str | None = None
