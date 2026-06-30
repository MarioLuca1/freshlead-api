"""Pydantic schemas for Subscription models."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


# ---------- Subscription Plan Schemas ----------


class SubscriptionPlanResponse(BaseModel):
    """Schema for subscription plan response."""

    id: uuid.UUID
    name: str
    description: str
    monthly_api_limit: int
    rate_limit_per_minute: int
    price_cents: int
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


# ---------- Subscription Schemas ----------


class SubscriptionResponse(BaseModel):
    """Schema for user subscription response."""

    id: uuid.UUID
    plan_id: uuid.UUID
    plan_name: str
    status: str
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CheckoutSessionResponse(BaseModel):
    """Schema for Stripe checkout session response."""

    session_id: str
    url: str

    model_config = ConfigDict(from_attributes=True)


class PortalSessionResponse(BaseModel):
    """Schema for Stripe customer portal session response."""

    url: str

    model_config = ConfigDict(from_attributes=True)
