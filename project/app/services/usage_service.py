"""Usage tracking service for FreshLead API."""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription import Subscription, SubscriptionPlan
from app.models.usage_log import UsageLog
from app.models.user import User


class UsageService:
    """Service for tracking API usage and generating usage statistics."""

    @staticmethod
    async def check_monthly_usage(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> tuple[int, int]:
        """Check the current month's API usage against the plan limit.

        Args:
            db: Database session.
            user_id: The user's UUID.

        Returns:
            Tuple of (usage_count, plan_limit).
        """
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        result = await db.execute(
            select(func.count(UsageLog.id))
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= month_start)
        )
        usage_count = result.scalar() or 0

        plan_limit = await UsageService._get_plan_limit(db, user_id)

        return usage_count, plan_limit

    @staticmethod
    async def log_request(
        db: AsyncSession,
        user_id: uuid.UUID,
        api_key_id: uuid.UUID | None,
        endpoint: str,
        method: str,
        status_code: int,
        response_size: int = 0,
        ip_address: str | None = None,
    ) -> None:
        """Log an API request.

        Args:
            db: Database session.
            user_id: The user making the request.
            api_key_id: The API key used (if any).
            endpoint: The API endpoint path.
            method: HTTP method.
            status_code: Response status code.
            response_size: Response body size in bytes.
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

    @staticmethod
    async def get_usage_stats(
        db: AsyncSession,
        user_id: uuid.UUID,
        days: int = 30,
    ) -> dict:
        """Get usage statistics for the dashboard.

        Args:
            db: Database session.
            user_id: The user's UUID.
            days: Number of days to look back.

        Returns:
            Dictionary with usage statistics.
        """
        now = datetime.now(timezone.utc)
        start_date = now - timedelta(days=days)

        # Total requests in period
        result = await db.execute(
            select(func.count(UsageLog.id))
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= start_date)
        )
        total_requests = result.scalar() or 0

        # Requests by endpoint
        result = await db.execute(
            select(
                UsageLog.endpoint,
                func.count(UsageLog.id).label("count"),
            )
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= start_date)
            .group_by(UsageLog.endpoint)
            .order_by(func.count(UsageLog.id).desc())
        )
        by_endpoint = [
            {"endpoint": row[0], "count": row[1]}
            for row in result.all()
        ]

        # Requests by day
        result = await db.execute(
            select(
                func.date_trunc("day", UsageLog.timestamp).label("day"),
                func.count(UsageLog.id).label("count"),
            )
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= start_date)
            .group_by(func.date_trunc("day", UsageLog.timestamp))
            .order_by(func.date_trunc("day", UsageLog.timestamp))
        )
        by_day = [
            {"date": row[0].strftime("%Y-%m-%d"), "count": row[1]}
            for row in result.all()
        ]

        # Status code distribution
        result = await db.execute(
            select(
                UsageLog.status_code,
                func.count(UsageLog.id).label("count"),
            )
            .where(UsageLog.user_id == user_id)
            .where(UsageLog.timestamp >= start_date)
            .group_by(UsageLog.status_code)
            .order_by(func.count(UsageLog.id).desc())
        )
        status_codes = [
            {"status_code": row[0], "count": row[1]}
            for row in result.all()
        ]

        # Monthly usage and limit
        usage_count, plan_limit = await UsageService.check_monthly_usage(db, user_id)

        return {
            "total_requests": total_requests,
            "period_days": days,
            "by_endpoint": by_endpoint,
            "by_day": by_day,
            "status_codes": status_codes,
            "monthly_usage": usage_count,
            "monthly_limit": plan_limit,
            "monthly_remaining": max(0, plan_limit - usage_count),
        }

    @staticmethod
    async def get_platform_usage_stats(
        db: AsyncSession,
    ) -> dict:
        """Get platform-wide usage statistics (for admin).

        Args:
            db: Database session.

        Returns:
            Dictionary with platform-wide usage statistics.
        """
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        # Total requests today
        result = await db.execute(
            select(func.count(UsageLog.id))
            .where(UsageLog.timestamp >= today_start)
        )
        requests_today = result.scalar() or 0

        # Total requests this month
        result = await db.execute(
            select(func.count(UsageLog.id))
            .where(UsageLog.timestamp >= month_start)
        )
        requests_this_month = result.scalar() or 0

        # Total requests all time
        result = await db.execute(select(func.count(UsageLog.id)))
        total_requests = result.scalar() or 0

        # Active users (made a request today)
        result = await db.execute(
            select(func.count(func.distinct(UsageLog.user_id)))
            .where(UsageLog.timestamp >= today_start)
        )
        active_users_today = result.scalar() or 0

        # Unique API keys used today
        result = await db.execute(
            select(func.count(func.distinct(UsageLog.api_key_id)))
            .where(UsageLog.timestamp >= today_start)
        )
        active_keys_today = result.scalar() or 0

        return {
            "requests_today": requests_today,
            "requests_this_month": requests_this_month,
            "total_requests": total_requests,
            "active_users_today": active_users_today,
            "active_keys_today": active_keys_today,
        }

    @staticmethod
    async def _get_plan_limit(db: AsyncSession, user_id: uuid.UUID) -> int:
        """Get the API limit for a user's active subscription plan."""
        result = await db.execute(
            select(SubscriptionPlan)
            .join(Subscription)
            .where(Subscription.user_id == user_id)
            .where(Subscription.status == "active")
            .order_by(Subscription.created_at.desc())
        )
        plan = result.scalar_one_or_none()

        if plan is not None:
            return plan.monthly_api_limit

        # Default free plan limit
        return 100
