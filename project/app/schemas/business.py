"""Pydantic schemas for Business model."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


# ---------- Business Schemas ----------


class BusinessBase(BaseModel):
    """Base business schema with shared attributes."""

    business_name: str = Field(..., min_length=1, max_length=255)
    registration_number: str = Field(..., min_length=1, max_length=100)
    registration_date: date
    status: str = Field(default="active")
    entity_type: str = Field(..., min_length=1, max_length=50)
    naics_code: str | None = Field(default=None, max_length=20)
    industry: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None)
    address_line1: str = Field(..., min_length=1, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=1, max_length=100)
    state: str = Field(..., min_length=1, max_length=10)
    zip_code: str = Field(..., min_length=1, max_length=20)
    country: str = Field(default="US", max_length=10)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=500)
    employee_count_range: str | None = Field(default=None, max_length=50)
    annual_revenue_range: str | None = Field(default=None, max_length=50)
    latitude: float | None = None
    longitude: float | None = None
    data_source: str = Field(..., min_length=1, max_length=100)
    confidence_score: float = Field(default=1.0, ge=0.0, le=1.0)


class BusinessCreate(BusinessBase):
    """Schema for creating a business record."""

    pass


class BusinessUpdate(BaseModel):
    """Schema for updating a business record."""

    business_name: str | None = Field(default=None, min_length=1, max_length=255)
    status: str | None = Field(default=None)
    naics_code: str | None = Field(default=None, max_length=20)
    industry: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None)
    address_line1: str | None = Field(default=None, min_length=1, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=10)
    zip_code: str | None = Field(default=None, min_length=1, max_length=20)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    website: str | None = Field(default=None, max_length=500)
    employee_count_range: str | None = Field(default=None, max_length=50)
    annual_revenue_range: str | None = Field(default=None, max_length=50)
    latitude: float | None = None
    longitude: float | None = None
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)

    model_config = ConfigDict(from_attributes=True)


class BusinessResponse(BusinessBase):
    """Schema for business response."""

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BusinessListResponse(BaseModel):
    """Schema for paginated business list response."""

    items: list[BusinessResponse]
    total: int
    page: int
    limit: int
    pages: int

    model_config = ConfigDict(from_attributes=True)


class BusinessSearchResponse(BaseModel):
    """Schema for business search response."""

    items: list[BusinessResponse]
    total: int
    page: int
    limit: int
    pages: int
    query: str

    model_config = ConfigDict(from_attributes=True)


class StateCount(BaseModel):
    """Count of businesses per state."""

    state: str
    count: int


class IndustryCount(BaseModel):
    """Count of businesses per industry."""

    industry: str
    count: int


class MonthlyTrend(BaseModel):
    """Monthly registration trend data point."""

    month: str
    count: int


class BusinessStatsResponse(BaseModel):
    """Schema for business statistics response."""

    total_businesses: int
    by_state: list[StateCount]
    by_industry: list[IndustryCount]
    monthly_trends: list[MonthlyTrend]

    model_config = ConfigDict(from_attributes=True)
