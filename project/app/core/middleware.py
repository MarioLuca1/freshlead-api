"""Middleware for API key authentication and subscription enforcement."""

import hashlib
import uuid
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import rate_limiter
from app.database import get_db
from app.models.api_key import APIKey
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.usage_log import UsageLog
from app.models.user import User


class APIKeyMiddleware:
    """Dependency that validates API keys and enforces subscription limits.

    Usage:
        @router.get("/businesses")
        async def list_businesses(
            auth: APIKeyAuth = Depends(APIKeyMiddleware()),
        ):
            ...
    """

    def __init__(self) -> None:
        pass

    async def __call__(
        self,
        request: Request,
        x_api_key: str = Header(..., alias="X-API-Key"),
        db: AsyncSession = Depends(get_db),
    ) -> "APIKeyAuth":
        """Validate the API key and enforce rate/subscription limits.

        Args:
            request: The incoming HTTP request.
            x_api_key: The API key from the X-API-Key header.
            db: Database session.

        Returns:
            APIKeyAuth object with user, api_key, and rate limit headers.

        Raises:
            HTTPException: If key is invalid, rate limited, or quota exceeded.
        """
        # Hash the provided key
        key_hash = hashlib.sha256(x_api_key.encode()).hexdigest()

        # Look up the API key
        result = await db.execute(
            select(APIKey)
            .where(APIKey.key_hash == key_hash)
            .where(APIKey.is_active == True)
        )
        api_key = result.scalar_one_or_none()

        if api_key is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or inactive API key",
                headers={"WWW-Authenticate": "X-API-Key"},
            )

        # Get the user
        result = await db.execute(
            select(User).where(User.id == api_key.user_id)
        )
        user = result.scalar_one_or_none()

        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive",
            )

        # Get subscription plan for rate limits
        plan = await self._get_user_plan(db, user.id)

        # Check rate limit
        rate_limit = api_key.rate_limit or plan.rate_limit_per_minute
        allowed, remaining, limit, reset_time = await rate_limiter.is_allowed(
            key=str(api_key.id),
            limit=rate_limit,
            window=60,
        )

        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_time),
                    "Retry-After": str(60),
                },
            )

        # Check monthly usage against plan limit
        monthly_usage = await self._get_monthly_usage(db, user.id)
        if monthly_usage >= plan.monthly_api_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Monthly API quota exceeded. "
                    f"Limit: {plan.monthly_api_limit} requests/month. "
                    f"Please upgrade your plan."
                ),
                headers={
                    "X-RateLimit-Limit": str(plan.monthly_api_limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        # Update last_used_at
        api_key.last_used_at = datetime.now(timezone.utc)
        await db.commit()

        # Build response headers
        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_time),
            "X-Monthly-Quota": str(plan.monthly_api_limit),
            "X-Monthly-Used": str(monthly_usage),
            "X-Monthly-Remaining": str(max(0, plan.monthly_api_limit - monthly_usage)),
        }

        return APIKeyAuth(
            user=user,
            api_key=api_key,
            plan=plan,
            rate_limit_headers=headers,
        )

    async def _get_user_plan(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> SubscriptionPlan:
        """Get the active subscription plan for a user.

        Falls back to the Free plan if no active subscription found.
        """
        # Find active subscription
        result = await db.execute(
            select(Subscription)
            .where(Subscription.user_id == user_id)
            .where(Subscription.status == "active")
            .order_by(Subscription.created_at.desc())
        )
        subscription = result.scalar_one_or_none()

        if subscription is not None:
            result = await db.execute(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.id == subscription.plan_id)
            )
            plan = result.scalar_one_or_none()
            if plan is not None:
                return plan

        # Fall back to Free plan
        result = await db.execute(
            select(SubscriptionPlan)
            .where(SubscriptionPlan.name == "Free")
            .where(SubscriptionPlan.is_active == True)
        )
        plan = result.scalar_one_or_none()

        if plan is None:
            # Return a default free plan if not seeded yet
            return SubscriptionPlan(
                name="Free",
                description="Free tier",
                monthly_api_limit=100,
                rate_limit_per_minute=10,
                price_cents=0,
                is_active=True,
            )

        return plan

    async def _get_monthly_usage(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> int:
        """Get the number of API calls made by a user in the current month."""
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        result = await db.execute(
            select(func.count(UsageLog.id))
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= month_start)
        )
        count = result.scalar()
        return count or 0


class APIKeyAuth:
    """Authenticated API key context passed to route handlers."""

    def __init__(
        self,
        user: User,
        api_key: APIKey,
        plan: SubscriptionPlan,
        rate_limit_headers: dict[str, str],
    ) -> None:
        self.user = user
        self.api_key = api_key
        self.plan = plan
        self.rate_limit_headers = rate_limit_headers


async def log_api_request(
    db: AsyncSession,
    user_id: uuid.UUID,
    api_key_id: uuid.UUID | None,
    endpoint: str,
    method: str,
    status_code: int,
    response_size: int = 0,
    ip_address: str | None = None,
) -> None:
    """Log an API request to the usage_logs table.

    Args:
        db: Database session.
        user_id: The user ID making the request.
        api_key_id: The API key ID used (if any).
        endpoint: The API endpoint path.
        method: HTTP method.
        status_code: HTTP response status code.
        response_size: Size of response body in bytes.
        ip_address: Client IP address.
    """
    log_entry = UsageLog(
        user_id=user_id,
        api_key_id=api_key_id,
        endpoint=endpoint,
        method=method,
        status_code=status_code,
        response_size=response_size,
        ip_address=ip_address,
    )
    db.add(log_entry)
    await db.commit()
