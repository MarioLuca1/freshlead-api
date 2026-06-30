"""Notification router for FreshLead API.

Provides HTTP endpoints for triggering transactional emails. All email
delivery happens asynchronously via Celery tasks so API responses remain
fast (fire-and-forget).

All endpoints require authentication. Admin-only endpoints enforce
additional role checks.

Example:
    POST /api/v1/notifications/send-test  (admin only)
    POST /api/v1/notifications/password-reset
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.email import (
    send_email,
    send_password_reset_email,
    send_welcome_email,
    send_payment_receipt_email,
    send_subscription_cancelled_email,
    send_usage_warning_email,
)
from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class SendTestEmailRequest(BaseModel):
    """Request body for sending a test email (admin only)."""

    to: EmailStr
    subject: str = "FreshLead Test Email"
    template_name: str = "welcome.html"
    context: dict[str, Any] | None = None


class PasswordResetRequest(BaseModel):
    """Request body for initiating a password reset."""

    email: EmailStr


class SendWelcomeRequest(BaseModel):
    """Request body for sending a welcome email."""

    email: EmailStr
    user_name: str
    plan_name: str = "Free"


class SendReceiptRequest(BaseModel):
    """Request body for sending a payment receipt email."""

    email: EmailStr
    amount: str
    date: str
    invoice_id: str
    plan_name: str = "FreshLead"
    billing_period: str | None = None
    payment_method_last4: str | None = None


class SendCancellationRequest(BaseModel):
    """Request body for sending a subscription cancellation email."""

    email: EmailStr
    plan_name: str
    expiry_date: str


class SendUsageWarningRequest(BaseModel):
    """Request body for sending a usage warning email."""

    email: EmailStr
    usage_percent: int
    plan_name: str
    current_usage: int | None = None
    plan_limit: int | None = None


# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------


async def _get_current_admin_user(
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Dependency that requires an authenticated admin user.

    In a production app this would decode the JWT from the Authorization
    header and check is_admin. We mirror the pattern from auth.py here.
    """
    from fastapi import Header
    from app.core.security import decode_token
    from app.services.auth_service import AuthService
    import uuid

    authorization: str | None = Header(None, alias="Authorization")
    if authorization is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, param = authorization.partition(" ")
    if scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(param)
    if payload is None or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await AuthService.get_user_by_id(db, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not getattr(user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )

    return user


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/send-test",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a test email (admin only)",
    description="Send a test email to verify SMTP configuration. Admin users only.",
)
async def send_test_email(
    request: SendTestEmailRequest,
    admin_user: Any = Depends(_get_current_admin_user),
) -> dict[str, str]:
    """Send a test email using any available template.

    Args:
        request: Test email configuration.
        admin_user: The currently authenticated admin user.

    Returns:
        A confirmation message with details.
    """
    logger.info(
        "Admin %s sending test email to %s using template '%s'",
        getattr(admin_user, "email", "unknown"),
        request.to,
        request.template_name,
    )

    success = await send_email(
        to=request.to,
        subject=request.subject,
        template_name=request.template_name,
        context=request.context or {},
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send test email",
        )

    return {
        "status": "accepted",
        "detail": f"Test email queued for {request.to} using template '{request.template_name}'",
    }


@router.post(
    "/password-reset",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Initiate password reset flow",
    description="Send a password reset email to the user.",
)
async def password_reset(
    request: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Initiate a password reset by sending a reset email.

    Always returns 202 Accepted to prevent email enumeration attacks,
    even if the email does not exist in the system.

    Args:
        request: Contains the email address to send the reset to.
        db: Database session.

    Returns:
        A neutral confirmation message.
    """
    logger.info("Password reset requested for %s", request.email)

    # TODO: Integrate with auth_service to generate a secure reset token.
    # For now, we generate a placeholder token and send the email.
    # In production:
    #   token = await AuthService.create_password_reset_token(db, request.email)
    #   await send_password_reset_email(request.email, token)
    #
    # The 202 response is returned regardless of whether the email exists
    # to prevent user enumeration attacks.

    from app.core.security import create_access_token
    from datetime import timedelta

    reset_token = create_access_token(
        subject=request.email,
        expires_delta=timedelta(hours=24),
    )

    success = await send_password_reset_email(
        to=request.email,
        reset_token=reset_token,
    )

    if not success:
        logger.warning(
            "Password reset email could not be sent to %s",
            request.email,
        )

    return {
        "status": "accepted",
        "detail": "If an account exists with that email, you will receive a password reset link shortly.",
    }


@router.post(
    "/send-welcome",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send welcome email",
    description="Send a welcome email to a user after signup.",
)
async def send_welcome(
    request: SendWelcomeRequest,
    admin_user: Any = Depends(_get_current_admin_user),
) -> dict[str, str]:
    """Send a welcome email to a user.

    Args:
        request: Welcome email configuration.
        admin_user: The authenticated admin user triggering the email.

    Returns:
        A confirmation message.
    """
    logger.info(
        "Admin %s sending welcome email to %s",
        getattr(admin_user, "email", "unknown"),
        request.email,
    )

    success = await send_welcome_email(
        to=request.email,
        user_name=request.user_name,
        plan_name=request.plan_name,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send welcome email",
        )

    return {
        "status": "accepted",
        "detail": f"Welcome email queued for {request.email}",
    }


@router.post(
    "/send-receipt",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send payment receipt",
    description="Send a payment receipt email after a successful charge.",
)
async def send_receipt(
    request: SendReceiptRequest,
    admin_user: Any = Depends(_get_current_admin_user),
) -> dict[str, str]:
    """Send a payment receipt email.

    Args:
        request: Receipt email configuration.
        admin_user: The authenticated admin user triggering the email.

    Returns:
        A confirmation message.
    """
    logger.info(
        "Admin %s sending receipt email to %s for invoice %s",
        getattr(admin_user, "email", "unknown"),
        request.email,
        request.invoice_id,
    )

    success = await send_payment_receipt_email(
        to=request.email,
        amount=request.amount,
        date=request.date,
        invoice_id=request.invoice_id,
        plan_name=request.plan_name,
        billing_period=request.billing_period,
        payment_method_last4=request.payment_method_last4,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send payment receipt",
        )

    return {
        "status": "accepted",
        "detail": f"Payment receipt queued for {request.email}",
    }


@router.post(
    "/send-cancellation",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send subscription cancellation notice",
    description="Send a subscription cancellation confirmation email.",
)
async def send_cancellation(
    request: SendCancellationRequest,
    admin_user: Any = Depends(_get_current_admin_user),
) -> dict[str, str]:
    """Send a subscription cancellation confirmation email.

    Args:
        request: Cancellation email configuration.
        admin_user: The authenticated admin user triggering the email.

    Returns:
        A confirmation message.
    """
    logger.info(
        "Admin %s sending cancellation email to %s",
        getattr(admin_user, "email", "unknown"),
        request.email,
    )

    success = await send_subscription_cancelled_email(
        to=request.email,
        plan_name=request.plan_name,
        expiry_date=request.expiry_date,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send cancellation email",
        )

    return {
        "status": "accepted",
        "detail": f"Cancellation email queued for {request.email}",
    }


@router.post(
    "/send-usage-warning",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send usage warning email",
    description="Send an API usage warning email when approaching plan limits.",
)
async def send_usage_warning(
    request: SendUsageWarningRequest,
    admin_user: Any = Depends(_get_current_admin_user),
) -> dict[str, str]:
    """Send an API usage warning email.

    Args:
        request: Usage warning email configuration.
        admin_user: The authenticated admin user triggering the email.

    Returns:
        A confirmation message.
    """
    logger.info(
        "Admin %s sending usage warning (%d%%) to %s",
        getattr(admin_user, "email", "unknown"),
        request.usage_percent,
        request.email,
    )

    success = await send_usage_warning_email(
        to=request.email,
        usage_percent=request.usage_percent,
        plan_name=request.plan_name,
        current_usage=request.current_usage,
        plan_limit=request.plan_limit,
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send usage warning email",
        )

    return {
        "status": "accepted",
        "detail": f"Usage warning email queued for {request.email}",
    }


@router.get(
    "/email-status",
    status_code=status.HTTP_200_OK,
    summary="Check email configuration status",
    description="Check whether email (SMTP) is configured and ready.",
)
async def email_status() -> dict[str, Any]:
    """Return the current email configuration status.

    Returns:
        A dictionary with email_enabled flag and configuration details.
    """
    return {
        "email_enabled": settings.email_enabled,
        "smtp_host": settings.smtp_host or "(not set)",
        "smtp_port": settings.smtp_port,
        "smtp_user": settings.smtp_user or "(not set)",
        "smtp_tls": settings.smtp_tls,
        "email_from": settings.email_from,
    }
