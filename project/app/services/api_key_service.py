"""API key service for FreshLead API."""

import hashlib
import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_key import APIKey
from app.models.subscription import SubscriptionPlan
from app.schemas.api_key import APIKeyCreate, APIKeyUpdate

# API key prefix for easy identification
KEY_PREFIX = "fl_"
KEY_LENGTH = 48  # Length of random part after prefix


class APIKeyService:
    """Service for API key generation, validation, and management."""

    @staticmethod
    def _generate_key() -> str:
        """Generate a new secure random API key.

        Returns:
            A new API key string with prefix.
        """
        random_part = secrets.token_urlsafe(KEY_LENGTH)
        # Remove padding characters and trim to exact length
        random_part = random_part.replace("-", "").replace("_", "")[:KEY_LENGTH]
        return f"{KEY_PREFIX}{random_part}"

    @staticmethod
    def _hash_key(key: str) -> str:
        """Compute SHA-256 hash of an API key.

        Args:
            key: The API key string.

        Returns:
            Hex-encoded SHA-256 hash.
        """
        return hashlib.sha256(key.encode()).hexdigest()

    @staticmethod
    async def create_api_key(
        db: AsyncSession,
        user_id: uuid.UUID,
        key_data: APIKeyCreate,
    ) -> tuple[APIKey, str]:
        """Create a new API key for a user.

        Args:
            db: Database session.
            user_id: The user's UUID.
            key_data: API key creation data.

        Returns:
            Tuple of (APIKey model instance, plain text key).
            The plain text key is only returned ONCE at creation.
        """
        # Generate a new key
        plain_key = APIKeyService._generate_key()
        key_hash = APIKeyService._hash_key(plain_key)

        # Get user's plan for default rate limit
        rate_limit = key_data.rate_limit
        if rate_limit is None:
            rate_limit = await APIKeyService._get_default_rate_limit(db, user_id)

        # Create the key record
        api_key = APIKey(
            user_id=user_id,
            key_hash=key_hash,
            name=key_data.name,
            is_active=True,
            rate_limit=rate_limit,
        )

        db.add(api_key)
        await db.commit()
        await db.refresh(api_key)

        return api_key, plain_key

    @staticmethod
    async def list_api_keys(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> list[APIKey]:
        """List all API keys for a user.

        Args:
            db: Database session.
            user_id: The user's UUID.

        Returns:
            List of APIKey model instances.
        """
        result = await db.execute(
            select(APIKey)
            .where(APIKey.user_id == user_id)
            .order_by(APIKey.created_at.desc())
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_api_key(
        db: AsyncSession,
        key_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> APIKey | None:
        """Get a specific API key belonging to a user.

        Args:
            db: Database session.
            key_id: The API key's UUID.
            user_id: The owner's UUID.

        Returns:
            The APIKey if found, None otherwise.
        """
        result = await db.execute(
            select(APIKey)
            .where(APIKey.id == key_id)
            .where(APIKey.user_id == user_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def update_api_key(
        db: AsyncSession,
        key_id: uuid.UUID,
        user_id: uuid.UUID,
        update_data: APIKeyUpdate,
    ) -> APIKey:
        """Update an API key's name, status, or rate limit.

        Args:
            db: Database session.
            key_id: The API key's UUID.
            user_id: The owner's UUID.
            update_data: Fields to update.

        Returns:
            The updated APIKey.

        Raises:
            HTTPException: If key not found.
        """
        api_key = await APIKeyService.get_api_key(db, key_id, user_id)

        if api_key is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API key not found",
            )

        if update_data.name is not None:
            api_key.name = update_data.name
        if update_data.is_active is not None:
            api_key.is_active = update_data.is_active
        if update_data.rate_limit is not None:
            api_key.rate_limit = update_data.rate_limit

        await db.commit()
        await db.refresh(api_key)

        return api_key

    @staticmethod
    async def revoke_api_key(
        db: AsyncSession,
        key_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Revoke (delete) an API key.

        Args:
            db: Database session.
            key_id: The API key's UUID.
            user_id: The owner's UUID.

        Raises:
            HTTPException: If key not found.
        """
        api_key = await APIKeyService.get_api_key(db, key_id, user_id)

        if api_key is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API key not found",
            )

        await db.delete(api_key)
        await db.commit()

    @staticmethod
    async def validate_api_key(db: AsyncSession, key: str) -> APIKey | None:
        """Validate an API key by its plain text value.

        Args:
            db: Database session.
            key: The plain text API key.

        Returns:
            The APIKey if valid and active, None otherwise.
        """
        key_hash = APIKeyService._hash_key(key)

        result = await db.execute(
            select(APIKey)
            .where(APIKey.key_hash == key_hash)
            .where(APIKey.is_active == True)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def _get_default_rate_limit(
        db: AsyncSession,
        user_id: uuid.UUID,
    ) -> int:
        """Get the default rate limit for a user based on their subscription."""
        from app.models.subscription import Subscription

        result = await db.execute(
            select(SubscriptionPlan)
            .join(Subscription)
            .where(Subscription.user_id == user_id)
            .where(Subscription.status == "active")
            .order_by(Subscription.created_at.desc())
        )
        plan = result.scalar_one_or_none()

        if plan is not None:
            return plan.rate_limit_per_minute

        # Default rate limit if no active subscription
        return 60
