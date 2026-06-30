"""Pydantic schemas for API Key model."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------- API Key Schemas ----------


class APIKeyBase(BaseModel):
    """Base API key schema."""

    name: str = Field(..., min_length=1, max_length=100)


class APIKeyCreate(APIKeyBase):
    """Schema for creating a new API key."""

    rate_limit: int | None = Field(default=None, ge=1, le=10000)


class APIKeyUpdate(BaseModel):
    """Schema for updating an API key."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None
    rate_limit: int | None = Field(default=None, ge=1, le=10000)

    model_config = ConfigDict(from_attributes=True)


class APIKeyResponse(BaseModel):
    """Schema for API key response (without the actual key)."""

    id: uuid.UUID
    name: str
    is_active: bool
    rate_limit: int
    created_at: datetime
    last_used_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class APIKeyCreateResponse(APIKeyResponse):
    """Schema for API key creation — includes the full key ONCE."""

    key: str

    model_config = ConfigDict(from_attributes=True)
