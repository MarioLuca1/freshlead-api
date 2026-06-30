"""Billing router for FreshLead API."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.schemas.subscription import CheckoutSessionResponse, PortalSessionResponse
from app.services.billing_service import BillingService

# Import auth dependency
from app.routers.auth import get_current_user

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.post(
    "/checkout",
    response_model=CheckoutSessionResponse,
)
async def create_checkout(
    plan_id: str,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a Stripe checkout session for subscription.

    Args:
        plan_id: The subscription plan UUID.

    Returns:
        Checkout session ID and URL.
    """
    import uuid

    try:
        plan_uuid = uuid.UUID(plan_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid plan ID",
        )

    success_url = f"{settings.frontend_url}/subscription?success=true"
    cancel_url = f"{settings.frontend_url}/subscription?canceled=true"

    result = await BillingService.create_checkout_session(
        db,
        current_user.id,
        plan_uuid,
        success_url,
        cancel_url,
    )
    return result


@router.post(
    "/portal",
    response_model=PortalSessionResponse,
)
async def create_portal(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a Stripe customer portal session.

    Returns:
        Portal session URL.
    """
    return_url = f"{settings.frontend_url}/subscription"

    result = await BillingService.create_portal_session(
        db,
        current_user.id,
        return_url,
    )
    return result


@router.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
)
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Handle Stripe webhook events.

    Processes subscription lifecycle events:
    - checkout.session.completed
    - invoice.paid
    - invoice.payment_failed
    - customer.subscription.deleted

    Returns:
        Status confirmation.
    """
    return await BillingService.handle_webhook(db, request)
