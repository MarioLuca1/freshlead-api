"""Async email service for FreshLead API.

This module provides async email sending capabilities using aiosmtplib with
Jinja2 HTML templates. It gracefully degrades to logging when SMTP is not
configured, making it safe to run in development without email credentials.

Supported email types:
    - Generic HTML/text emails
    - Password reset emails
    - Welcome emails
    - Payment receipt emails
    - Subscription cancellation notices
    - API usage warning emails

Example:
    from app.core.email import send_welcome_email
    await send_welcome_email("user@example.com", user_name="Alice")
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

import aiosmtplib
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Jinja2 template setup
# ---------------------------------------------------------------------------

# Resolve template directory relative to this file
_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates" / "email"

_jinja_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _render_template(template_name: str, context: dict[str, Any]) -> str:
    """Render a Jinja2 email template with the provided context.

    Automatically injects common variables available to all templates:
        - frontend_url: from settings.frontend_url
        - current_year: current UTC year

    Args:
        template_name: Name of the template file (e.g., "welcome.html").
        context: Dictionary of variables to pass to the template.

    Returns:
        Rendered HTML string.
    """
    template = _jinja_env.get_template(template_name)
    ctx = {
        "frontend_url": settings.frontend_url,
        "current_year": datetime.now(timezone.utc).year,
        **context,
    }
    return template.render(ctx)


# ---------------------------------------------------------------------------
# Low-level transport
# ---------------------------------------------------------------------------


async def _send_smtp_email(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str | None = None,
) -> bool:
    """Send an email via aiosmtplib.

    Args:
        to_email: Recipient email address.
        subject: Email subject line.
        html_body: HTML email body.
        text_body: Optional plain-text fallback.

    Returns:
        True if the email was sent successfully, False otherwise.
    """
    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = settings.email_from
    message["To"] = to_email

    # Plain-text fallback
    if text_body:
        message.attach(MIMEText(text_body, "plain", "utf-8"))

    # HTML body
    message.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        await aiosmtplib.send(
            message,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user or None,
            password=settings.smtp_password or None,
            start_tls=settings.smtp_tls,
        )
        logger.info("Email sent successfully to %s (subject: %s)", to_email, subject)
        return True
    except Exception as exc:
        logger.error("Failed to send email to %s: %s", to_email, exc, exc_info=True)
        return False


def _log_email_fallback(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: str | None = None,
) -> bool:
    """Log email content instead of sending (SMTP not configured).

    This ensures the application never crashes due to missing email
    configuration while still making email content visible in logs.

    Args:
        to_email: Recipient email address.
        subject: Email subject line.
        html_body: HTML email body.
        text_body: Optional plain-text fallback.

    Returns:
        True (always, since this is a graceful fallback).
    """
    logger.info(
        "[EMAIL FALLBACK — SMTP not configured]\n"
        "  To:       %s\n"
        "  From:     %s\n"
        "  Subject:  %s\n"
        "  Text:     %s\n"
        "  HTML:     %s chars",
        to_email,
        settings.email_from,
        subject,
        text_body and text_body[:200] or "(none)",
        len(html_body),
    )
    return True


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def send_email(
    to: str,
    subject: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    text_body: str | None = None,
) -> bool:
    """Send a generic HTML email using a Jinja2 template.

    If SMTP is not configured (settings.email_enabled is False), the email
    content is logged instead of sent.

    Args:
        to: Recipient email address.
        subject: Email subject line.
        template_name: Name of the Jinja2 template file (relative to the
            templates/email directory).
        context: Variables to pass to the template renderer.
        text_body: Optional plain-text fallback body.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    ctx = context or {}
    html_body = _render_template(template_name, ctx)

    if settings.email_enabled:
        return await _send_smtp_email(to, subject, html_body, text_body)

    return _log_email_fallback(to, subject, html_body, text_body)


async def send_password_reset_email(
    to: str,
    reset_token: str,
) -> bool:
    """Send a password reset email with a secure reset link.

    The reset link expires in 24 hours as indicated in the email content.
    The actual token expiration is enforced by the auth service, not here.

    Args:
        to: Recipient email address.
        reset_token: The secure one-time password reset token.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    reset_url = f"{settings.frontend_url}/reset-password?token={reset_token}"
    subject = "Reset your FreshLead password"
    context: dict[str, Any] = {
        "reset_url": reset_url,
        "reset_token": reset_token,
    }
    text_body = (
        "You requested a password reset for your FreshLead account.\n\n"
        f"Reset your password: {reset_url}\n\n"
        "This link expires in 24 hours.\n\n"
        "If you didn't request this, please ignore this email.\n"
    )

    return await send_email(
        to=to,
        subject=subject,
        template_name="password_reset.html",
        context=context,
        text_body=text_body,
    )


async def send_welcome_email(
    to: str,
    user_name: str,
    plan_name: str = "Free",
) -> bool:
    """Send a welcome email to a new user after successful signup.

    Args:
        to: Recipient email address.
        user_name: The user's first name or full name for personalization.
        plan_name: The name of the user's subscription plan tier.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    subject = "Welcome to FreshLead — Your API keys are ready"
    context: dict[str, Any] = {
        "user_name": user_name,
        "plan_name": plan_name,
    }
    text_body = (
        f"Welcome to FreshLead, {user_name}!\n\n"
        "Your account is active and your API keys are ready.\n\n"
        f"Plan: {plan_name}\n\n"
        "Get started:\n"
        f"  - Dashboard: {settings.frontend_url}/dashboard\n"
        "  - API Docs: https://docs.freshlead.dev\n"
        f"  - API Keys: {settings.frontend_url}/dashboard/api-keys\n\n"
        "Need help? Contact support@freshlead.dev\n"
    )

    return await send_email(
        to=to,
        subject=subject,
        template_name="welcome.html",
        context=context,
        text_body=text_body,
    )


async def send_payment_receipt_email(
    to: str,
    amount: str,
    date: str,
    invoice_id: str,
    plan_name: str = "FreshLead",
    billing_period: str | None = None,
    payment_method_last4: str | None = None,
) -> bool:
    """Send a payment receipt after a successful Stripe charge.

    Args:
        to: Recipient email address.
        amount: Formatted amount string (e.g., "29.00").
        date: Formatted date string for the payment.
        invoice_id: The Stripe invoice ID.
        plan_name: The name of the subscribed plan.
        billing_period: Optional human-readable billing period.
        payment_method_last4: Last 4 digits of the payment card.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    subject = f"FreshLead Receipt — {plan_name} Subscription"
    context: dict[str, Any] = {
        "amount": amount,
        "date": date,
        "invoice_id": invoice_id,
        "plan_name": plan_name,
        "billing_period": billing_period,
        "payment_method_last4": payment_method_last4,
    }
    text_body = (
        f"Thank you for your payment!\n\n"
        f"Plan: {plan_name}\n"
        f"Amount: ${amount}\n"
        f"Date: {date}\n"
        f"Invoice: {invoice_id}\n"
        f"{'Billing Period: ' + billing_period + chr(10) if billing_period else ''}"
        f"{'Card: **** ' + payment_method_last4 + chr(10) if payment_method_last4 else ''}"
        f"\nView billing dashboard: {settings.frontend_url}/dashboard/billing\n"
    )

    return await send_email(
        to=to,
        subject=subject,
        template_name="payment_receipt.html",
        context=context,
        text_body=text_body,
    )


async def send_subscription_cancelled_email(
    to: str,
    plan_name: str,
    expiry_date: str,
    exit_survey_url: str | None = None,
) -> bool:
    """Send a subscription cancellation confirmation email.

    Args:
        to: Recipient email address.
        plan_name: The name of the cancelled plan.
        expiry_date: Human-readable date when access expires.
        exit_survey_url: Optional URL for an exit survey.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    subject = "Your FreshLead subscription has been cancelled"
    context: dict[str, Any] = {
        "plan_name": plan_name,
        "expiry_date": expiry_date,
        "exit_survey_url": exit_survey_url,
    }
    text_body = (
        "Your FreshLead subscription has been cancelled.\n\n"
        f"Plan: {plan_name}\n"
        f"Access until: {expiry_date}\n\n"
        "You can reactivate at any time before this date:\n"
        f"{settings.frontend_url}/dashboard/billing?action=reactivate\n\n"
        "Thank you for using FreshLead!\n"
    )

    return await send_email(
        to=to,
        subject=subject,
        template_name="subscription_cancelled.html",
        context=context,
        text_body=text_body,
    )


async def send_usage_warning_email(
    to: str,
    usage_percent: int,
    plan_name: str,
    current_usage: int | None = None,
    plan_limit: int | None = None,
) -> bool:
    """Send an API usage warning when approaching plan limits.

    Args:
        to: Recipient email address.
        usage_percent: Integer percentage (0-100) of API calls used.
        plan_name: The name of the current plan.
        current_usage: Number of API calls used so far.
        plan_limit: Total API call limit for the plan.

    Returns:
        True if the email was sent (or logged) successfully.
    """
    subject = f"You're at {usage_percent}% of your FreshLead API limit"
    context: dict[str, Any] = {
        "usage_percent": usage_percent,
        "plan_name": plan_name,
        "current_usage": current_usage or 0,
        "plan_limit": plan_limit or 0,
        "remaining": (plan_limit or 0) - (current_usage or 0),
    }
    text_body = (
        f"Heads up: you've used {usage_percent}% of your {plan_name} plan API calls.\n\n"
        f"{current_usage or 'N/A'} / {plan_limit or 'N/A'} calls used\n\n"
        "Upgrade to keep your integrations running:\n"
        f"{settings.frontend_url}/dashboard/upgrade\n\n"
        f"View usage details: {settings.frontend_url}/dashboard/usage\n"
    )

    return await send_email(
        to=to,
        subject=subject,
        template_name="usage_warning.html",
        context=context,
        text_body=text_body,
    )
