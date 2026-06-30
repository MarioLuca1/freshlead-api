"""Billing service for Stripe integration."""

import uuid

import stripe
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.user import User

# Configure Stripe
stripe.api_key = settings.stripe_secret_key


class BillingService:
    """Service for handling Stripe billing operations."""

    @staticmethod
    async def create_checkout_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
        success_url: str,
        cancel_url: str,
    ) -> dict:
        """Create a Stripe checkout session for subscription.

        Args:
            db: Database session.
            user_id: The subscribing user's UUID.
            plan_id: The subscription plan's UUID.
            success_url: Redirect URL after successful payment.
            cancel_url: Redirect URL after cancelled payment.

        Returns:
            Dictionary with session_id and checkout URL.

        Raises:
            HTTPException: If plan not found or Stripe error.
        """
        # Get the plan
        result = await db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id)
        )
        plan = result.scalar_one_or_none()

        if plan is None or not plan.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subscription plan not found",
            )

        # Get the user
        result = await db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        # Free plan doesn't need checkout
        if plan.price_cents == 0:
            # Create or update free subscription directly
            await BillingService._create_free_subscription(db, user_id, plan_id)
            return {
                "session_id": "",
                "url": success_url,
            }

        try:
            # Get or create Stripe customer
            customer_id = await BillingService._get_or_create_customer(user)

            # Create checkout session
            session = stripe.checkout.Session.create(
                customer=customer_id,
                payment_method_types=["card"],
                line_items=[
                    {
                        "price": plan.stripe_price_id,
                        "quantity": 1,
                    }
                ],
                mode="subscription",
                success_url=success_url,
                cancel_url=cancel_url,
                metadata={
                    "user_id": str(user_id),
                    "plan_id": str(plan_id),
                },
            )

            return {
                "session_id": session.id,
                "url": session.url,
            }

        except stripe.error.StripeError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stripe error: {str(e)}",
            )

    @staticmethod
    async def create_portal_session(
        db: AsyncSession,
        user_id: uuid.UUID,
        return_url: str,
    ) -> dict:
        """Create a Stripe customer portal session.

        Args:
            db: Database session.
            user_id: The user's UUID.
            return_url: URL to return to after portal session.

        Returns:
            Dictionary with portal session URL.

        Raises:
            HTTPException: If user has no Stripe customer ID.
        """
        result = await db.execute(
            select(User).where(User.id == user_id)
        )
        user = result.scalar_one_or_none()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        try:
            # Get or create customer
            customer_id = await BillingService._get_or_create_customer(user)

            session = stripe.billing_portal.Session.create(
                customer=customer_id,
                return_url=return_url,
            )

            return {"url": session.url}

        except stripe.error.StripeError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stripe error: {str(e)}",
            )

    @staticmethod
    async def handle_webhook(db: AsyncSession, request: Request) -> dict:
        """Handle Stripe webhook events.

        Processes:
        - checkout.session.completed: New subscription
        - invoice.paid: Successful payment
        - invoice.payment_failed: Failed payment
        - customer.subscription.deleted: Subscription cancelled

        Args:
            db: Database session.
            request: The incoming webhook request.

        Returns:
            Dictionary with status message.
        """
        payload = await request.body()
        sig_header = request.headers.get("stripe-signature")

        try:
            event = stripe.Webhook.construct_event(
                payload,
                sig_header,
                settings.stripe_webhook_secret,
            )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid payload",
            )
        except stripe.error.SignatureVerificationError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid signature",
            )

        event_type = event["type"]
        data = event["data"]["object"]

        if event_type == "checkout.session.completed":
            await BillingService._handle_checkout_completed(db, data)

        elif event_type == "invoice.paid":
            await BillingService._handle_invoice_paid(db, data)

        elif event_type == "invoice.payment_failed":
            await BillingService._handle_invoice_failed(db, data)

        elif event_type == "customer.subscription.deleted":
            await BillingService._handle_subscription_deleted(db, data)

        return {"status": "success"}

    @staticmethod
    async def _get_or_create_customer(user: User) -> str:
        """Get or create a Stripe customer for a user.

        Uses email to look up existing customer.
        """
        # Search for existing customer by email
        customers = stripe.Customer.list(email=user.email, limit=1)

        if customers.data:
            return customers.data[0].id

        # Create new customer
        customer = stripe.Customer.create(
            email=user.email,
            name=f"{user.first_name} {user.last_name}",
            metadata={"user_id": str(user.id)},
        )
        return customer.id

    @staticmethod
    async def _create_free_subscription(
        db: AsyncSession,
        user_id: uuid.UUID,
        plan_id: uuid.UUID,
    ) -> Subscription:
        """Create a free subscription directly (no Stripe needed)."""
        # Deactivate any existing active subscriptions
        result = await db.execute(
            select(Subscription)
            .where(Subscription.user_id == user_id)
            .where(Subscription.status == "active")
        )
        for sub in result.scalars():
            sub.status = "canceled"

        # Create new free subscription
        subscription = Subscription(
            user_id=user_id,
            plan_id=plan_id,
            status="active",
            cancel_at_period_end=False,
        )
        db.add(subscription)
        await db.commit()
        await db.refresh(subscription)

        return subscription

    @staticmethod
    async def _handle_checkout_completed(
        db: AsyncSession,
        data: dict,
    ) -> None:
        """Handle checkout.session.completed event."""
        metadata = data.get("metadata", {})
        user_id = uuid.UUID(metadata.get("user_id"))
        plan_id = uuid.UUID(metadata.get("plan_id"))

        # Get subscription details from Stripe
        stripe_sub_id = data.get("subscription")

        if stripe_sub_id:
            stripe_sub = stripe.Subscription.retrieve(stripe_sub_id)

            # Deactivate existing subscriptions
            result = await db.execute(
                select(Subscription)
                .where(Subscription.user_id == user_id)
                .where(Subscription.status == "active")
            )
            for sub in result.scalars():
                sub.status = "canceled"

            # Create new subscription record
            import datetime

            subscription = Subscription(
                user_id=user_id,
                plan_id=plan_id,
                stripe_subscription_id=stripe_sub_id,
                status="active",
                current_period_start=datetime.datetime.fromtimestamp(
                    stripe_sub.current_period_start,
                    tz=datetime.timezone.utc,
                ),
                current_period_end=datetime.datetime.fromtimestamp(
                    stripe_sub.current_period_end,
                    tz=datetime.timezone.utc,
                ),
                cancel_at_period_end=stripe_sub.cancel_at_period_end,
            )
            db.add(subscription)
            await db.commit()

    @staticmethod
    async def _handle_invoice_paid(db: AsyncSession, data: dict) -> None:
        """Handle invoice.paid event — subscription is active."""
        stripe_sub_id = data.get("subscription")
        if not stripe_sub_id:
            return

        result = await db.execute(
            select(Subscription)
            .where(Subscription.stripe_subscription_id == stripe_sub_id)
        )
        subscription = result.scalar_one_or_none()

        if subscription is not None:
            subscription.status = "active"
            import datetime

            stripe_sub = stripe.Subscription.retrieve(stripe_sub_id)
            subscription.current_period_start = (
                datetime.datetime.fromtimestamp(
                    stripe_sub.current_period_start,
                    tz=datetime.timezone.utc,
                )
            )
            subscription.current_period_end = (
                datetime.datetime.fromtimestamp(
                    stripe_sub.current_period_end,
                    tz=datetime.timezone.utc,
                )
            )
            await db.commit()

    @staticmethod
    async def _handle_invoice_failed(db: AsyncSession, data: dict) -> None:
        """Handle invoice.payment_failed event."""
        stripe_sub_id = data.get("subscription")
        if not stripe_sub_id:
            return

        result = await db.execute(
            select(Subscription)
            .where(Subscription.stripe_subscription_id == stripe_sub_id)
        )
        subscription = result.scalar_one_or_none()

        if subscription is not None:
            subscription.status = "past_due"
            await db.commit()

    @staticmethod
    async def _handle_subscription_deleted(
        db: AsyncSession,
        data: dict,
    ) -> None:
        """Handle customer.subscription.deleted event."""
        stripe_sub_id = data.get("id")
        if not stripe_sub_id:
            return

        result = await db.execute(
            select(Subscription)
            .where(Subscription.stripe_subscription_id == stripe_sub_id)
        )
        subscription = result.scalar_one_or_none()

        if subscription is not None:
            subscription.status = "canceled"
            await db.commit()

    @staticmethod
    async def get_revenue_metrics(db: AsyncSession) -> dict:
        """Get revenue metrics for admin dashboard.

        Args:
            db: Database session.

        Returns:
            Dictionary with revenue metrics.
        """
        from sqlalchemy import func

        # Count active paid subscriptions
        result = await db.execute(
            select(func.count(Subscription.id))
            .join(SubscriptionPlan)
            .where(Subscription.status == "active")
            .where(SubscriptionPlan.price_cents > 0)
        )
        paid_subscriptions = result.scalar() or 0

        # Count total active subscriptions
        result = await db.execute(
            select(func.count(Subscription.id))
            .where(Subscription.status == "active")
        )
        total_active = result.scalar() or 0

        # MRR (Monthly Recurring Revenue) in cents
        result = await db.execute(
            select(func.sum(SubscriptionPlan.price_cents))
            .join(Subscription)
            .where(Subscription.status == "active")
        )
        mrr_cents = result.scalar() or 0

        # Subscriptions by plan
        result = await db.execute(
            select(
                SubscriptionPlan.name,
                SubscriptionPlan.price_cents,
                func.count(Subscription.id).label("count"),
            )
            .join(Subscription)
            .where(Subscription.status == "active")
            .group_by(SubscriptionPlan.id)
            .order_by(SubscriptionPlan.price_cents)
        )
        by_plan = [
            {
                "plan_name": row[0],
                "price_cents": row[1],
                "active_subscriptions": row[2],
            }
            for row in result.all()
        ]

        return {
            "paid_subscriptions": paid_subscriptions,
            "total_active_subscriptions": total_active,
            "mrr_cents": mrr_cents,
            "mrr_dollars": mrr_cents / 100,
            "by_plan": by_plan,
        }
