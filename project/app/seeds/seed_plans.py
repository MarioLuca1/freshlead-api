"""Seed subscription plans for FreshLead API."""

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.subscription import SubscriptionPlan


# Subscription plan definitions
SUBSCRIPTION_PLANS = [
    {
        "name": "Free",
        "description": "Free tier with limited access. Perfect for testing and small projects.",
        "monthly_api_limit": 100,
        "rate_limit_per_minute": 10,
        "price_cents": 0,
        "stripe_price_id": None,
        "is_active": True,
    },
    {
        "name": "Starter",
        "description": "Starter plan for individuals and small teams. 1,000 API calls per month.",
        "monthly_api_limit": 1_000,
        "rate_limit_per_minute": 60,
        "price_cents": 4_900,  # $49.00
        "stripe_price_id": "price_starter",  # Replace with real Stripe price ID
        "is_active": True,
    },
    {
        "name": "Pro",
        "description": "Professional plan for growing businesses. 5,000 API calls per month.",
        "monthly_api_limit": 5_000,
        "rate_limit_per_minute": 120,
        "price_cents": 19_900,  # $199.00
        "stripe_price_id": "price_pro",  # Replace with real Stripe price ID
        "is_active": True,
    },
    {
        "name": "Enterprise",
        "description": "Enterprise plan with maximum throughput. 20,000 API calls per month.",
        "monthly_api_limit": 20_000,
        "rate_limit_per_minute": 300,
        "price_cents": 49_900,  # $499.00
        "stripe_price_id": "price_enterprise",  # Replace with real Stripe price ID
        "is_active": True,
    },
]


async def seed_subscription_plans() -> None:
    """Seed subscription plans into the database.

    Only creates plans that don't already exist (matched by name).
    """
    async with AsyncSessionLocal() as session:
        try:
            for plan_data in SUBSCRIPTION_PLANS:
                # Check if plan already exists
                result = await session.execute(
                    select(SubscriptionPlan).where(
                        SubscriptionPlan.name == plan_data["name"]
                    )
                )
                existing = result.scalar_one_or_none()

                if existing is None:
                    plan = SubscriptionPlan(**plan_data)
                    session.add(plan)

            await session.commit()
        except Exception:
            await session.rollback()
            raise
