"""Admin router for FreshLead API.

All endpoints require the is_admin flag on the user account.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.usage_log import UsageLog
from app.models.user import User
from app.services.billing_service import BillingService
from app.services.usage_service import UsageService

# Import auth dependency
from app.routers.auth import get_current_user

router = APIRouter(prefix="/admin", tags=["Admin"])


async def require_admin(
    current_user = Depends(get_current_user),
) -> User:
    """Dependency that requires the current user to be an admin.

    Args:
        current_user: The authenticated user.

    Returns:
        The user if admin.

    Raises:
        HTTPException: If user is not an admin.
    """
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


@router.get(
    "/users",
)
async def list_users(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=255),
) -> dict:
    """List all users (admin only).

    Query params:
        page: Page number.
        limit: Items per page.
        search: Optional email/name search.

    Returns:
        Paginated list of users.
    """
    query = select(User)
    count_query = select(func.count(User.id))

    if search:
        search_pattern = f"%{search}%"
        query = query.where(
            User.email.ilike(search_pattern)
            | User.first_name.ilike(search_pattern)
            | User.last_name.ilike(search_pattern)
        )
        count_query = count_query.where(
            User.email.ilike(search_pattern)
            | User.first_name.ilike(search_pattern)
            | User.last_name.ilike(search_pattern)
        )

    # Get total
    result = await db.execute(count_query)
    total = result.scalar() or 0

    # Paginate
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit).order_by(User.created_at.desc())

    result = await db.execute(query)
    users = result.scalars().all()

    return {
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "is_active": u.is_active,
                "is_admin": u.is_admin,
                "created_at": u.created_at,
            }
            for u in users
        ],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": (total + limit - 1) // limit if total > 0 else 1,
    }


@router.get(
    "/usage",
)
async def get_platform_usage(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get platform-wide usage statistics (admin only).

    Returns:
        Usage statistics across all users.
    """
    stats = await UsageService.get_platform_usage_stats(db)
    return stats


@router.get(
    "/revenue",
)
async def get_revenue(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get revenue metrics (admin only).

    Returns:
        Revenue metrics from Stripe subscriptions.
    """
    metrics = await BillingService.get_revenue_metrics(db)
    return metrics
