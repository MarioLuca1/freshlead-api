"""API Keys router for FreshLead API."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.api_key import (
    APIKeyCreate,
    APIKeyCreateResponse,
    APIKeyResponse,
    APIKeyUpdate,
)
from app.services.api_key_service import APIKeyService

# Import auth dependency from auth router
from app.routers.auth import get_current_user

router = APIRouter(prefix="/keys", tags=["API Keys"])


@router.get(
    "",
    response_model=list[APIKeyResponse],
)
async def list_keys(
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list:
    """List all API keys for the authenticated user.

    Returns:
        List of API keys (without the actual key values).
    """
    keys = await APIKeyService.list_api_keys(db, current_user.id)
    return keys


@router.post(
    "",
    response_model=APIKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_key(
    key_data: APIKeyCreate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new API key.

    The full API key is only returned ONCE at creation time.
    After that, only the key hash is stored and the key cannot be retrieved.

    Args:
        key_data: API key creation data (name, optional rate_limit).

    Returns:
        API key details including the plain text key (shown once).
    """
    api_key, plain_key = await APIKeyService.create_api_key(
        db,
        current_user.id,
        key_data,
    )

    return {
        "id": api_key.id,
        "name": api_key.name,
        "key": plain_key,
        "is_active": api_key.is_active,
        "rate_limit": api_key.rate_limit,
        "created_at": api_key.created_at,
        "last_used_at": api_key.last_used_at,
    }


@router.patch(
    "/{key_id}",
    response_model=APIKeyResponse,
)
async def update_key(
    key_id: uuid.UUID,
    update_data: APIKeyUpdate,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update an API key's name, status, or rate limit.

    Args:
        key_id: The API key's UUID.
        update_data: Fields to update.

    Returns:
        Updated API key details.
    """
    api_key = await APIKeyService.update_api_key(
        db,
        key_id,
        current_user.id,
        update_data,
    )
    return api_key


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_key(
    key_id: uuid.UUID,
    current_user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke (delete) an API key.

    Args:
        key_id: The API key's UUID.
    """
    await APIKeyService.revoke_api_key(db, key_id, current_user.id)
