"""Request models."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class InspectRequest(BaseModel):
    source: str = Field(..., min_length=1)


class ImportRequest(BaseModel):
    source: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    user_name: str = ""
    versions: dict = Field(default_factory=dict)


class RollbackRequest(BaseModel):
    import_id: str = Field(..., min_length=1)


class RestoreRequest(BaseModel):
    path: str = Field(..., min_length=1)
