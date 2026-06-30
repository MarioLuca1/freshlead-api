"""Authentication router for FreshLead API."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.database import get_db
from app.schemas.user import (
    TokenResponse,
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    token: str | None = None,
) -> Any:
    """Dependency to get the current authenticated user from a JWT token.

    In a real implementation, the token would come from an
    Authorization: Bearer <token> header, extracted via a custom dependency.
    For simplicity, we accept it as a query parameter here and validate it.
    """
    from fastapi import Header

    authorization: str = Header(None, alias="Authorization")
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

    return user


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Register a new user account.

    Args:
        user_data: Registration data (email, password, first_name, last_name).
        db: Database session.

    Returns:
        JWT token pair for the new user.
    """
    user = await AuthService.register_user(db, user_data)
    tokens = AuthService.create_token_pair(user.id)
    return tokens


@router.post(
    "/login",
    response_model=TokenResponse,
)
async def login(
    login_data: UserLogin,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Login and receive JWT tokens.

    Args:
        login_data: Login credentials (email, password).
        db: Database session.

    Returns:
        JWT token pair.
    """
    user = await AuthService.authenticate_user(db, login_data)
    tokens = AuthService.create_token_pair(user.id)
    return tokens


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
async def refresh(
    refresh_token: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Refresh JWT access token using a refresh token.

    Args:
        refresh_token: The refresh token string.
        db: Database session.

    Returns:
        New JWT token pair.
    """
    tokens = await AuthService.refresh_access_token(db, refresh_token)
    return tokens


@router.get(
    "/me",
    response_model=UserResponse,
)
async def get_me(
    current_user: Any = Depends(get_current_user),
) -> Any:
    """Get the current authenticated user's profile.

    Returns:
        User profile data.
    """
    return current_user


@router.patch(
    "/me",
    response_model=UserResponse,
)
async def update_me(
    update_data: UserUpdate,
    current_user: Any = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update the current user's profile.

    Args:
        update_data: Fields to update.
        current_user: The authenticated user.
        db: Database session.

    Returns:
        Updated user profile.
    """
    if update_data.first_name is not None:
        current_user.first_name = update_data.first_name
    if update_data.last_name is not None:
        current_user.last_name = update_data.last_name

    await db.commit()
    await db.refresh(current_user)
    return current_user
