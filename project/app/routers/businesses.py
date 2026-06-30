"""Business data router for FreshLead API.

All endpoints require a valid API key passed in the X-API-Key header.
"""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.middleware import APIKeyAuth, APIKeyMiddleware, log_api_request
from app.database import get_db
from app.models.business import Business
from app.schemas.business import (
    BusinessListResponse,
    BusinessResponse,
    BusinessSearchResponse,
    BusinessStatsResponse,
    IndustryCount,
    MonthlyTrend,
    StateCount,
)

router = APIRouter(prefix="/businesses", tags=["Business Data"])

# API key auth dependency
api_key_auth = APIKeyMiddleware()


async def _add_rate_limit_headers(
    response: Response,
    auth: APIKeyAuth,
) -> None:
    """Add rate limit headers to the response."""
    for key, value in auth.rate_limit_headers.items():
        response.headers[key] = str(value)


@router.get(
    "",
    response_model=BusinessListResponse,
)
async def list_businesses(
    request: Request,
    response: Response,
    auth: APIKeyAuth = Depends(api_key_auth),
    db: AsyncSession = Depends(get_db),
    state: str | None = Query(None, max_length=10),
    city: str | None = Query(None, max_length=100),
    industry: str | None = Query(None, max_length=100),
    entity_type: str | None = Query(None, max_length=50),
    registration_date_from: date | None = Query(None),
    registration_date_to: date | None = Query(None),
    naics_code: str | None = Query(None, max_length=20),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    sort_by: str = Query("created_at", regex="^(business_name|registration_date|city|state|created_at)$"),
    sort_order: str = Query("desc", regex="^(asc|desc)$"),
) -> dict:
    """List businesses with pagination and filters.

    Query params:
        state: Filter by state code (e.g., "CA").
        city: Filter by city name.
        industry: Filter by industry.
        entity_type: Filter by entity type (LLC, Corporation, etc.).
        registration_date_from: Filter by registration date (inclusive).
        registration_date_to: Filter by registration date (inclusive).
        naics_code: Filter by NAICS code.
        page: Page number (1-indexed).
        limit: Items per page (max 100).
        sort_by: Field to sort by.
        sort_order: Sort direction (asc or desc).

    Returns:
        Paginated list of businesses with rate limit headers.
    """
    # Build query
    query = select(Business)
    count_query = select(func.count(Business.id))

    # Apply filters
    if state:
        query = query.where(Business.state.ilike(state))
        count_query = count_query.where(Business.state.ilike(state))
    if city:
        query = query.where(Business.city.ilike(f"%{city}%"))
        count_query = count_query.where(Business.city.ilike(f"%{city}%"))
    if industry:
        query = query.where(Business.industry.ilike(f"%{industry}%"))
        count_query = count_query.where(Business.industry.ilike(f"%{industry}%"))
    if entity_type:
        query = query.where(Business.entity_type.ilike(entity_type))
        count_query = count_query.where(Business.entity_type.ilike(entity_type))
    if registration_date_from:
        query = query.where(Business.registration_date >= registration_date_from)
        count_query = count_query.where(Business.registration_date >= registration_date_from)
    if registration_date_to:
        query = query.where(Business.registration_date <= registration_date_to)
        count_query = count_query.where(Business.registration_date <= registration_date_to)
    if naics_code:
        query = query.where(Business.naics_code == naics_code)
        count_query = count_query.where(Business.naics_code == naics_code)

    # Get total count
    result = await db.execute(count_query)
    total = result.scalar() or 0

    # Apply sorting
    sort_column = getattr(Business, sort_by, Business.created_at)
    if sort_order == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(sort_column)

    # Apply pagination
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    # Execute
    result = await db.execute(query)
    businesses = list(result.scalars().all())

    pages = (total + limit - 1) // limit if total > 0 else 1

    # Log the request
    await log_api_request(
        db=db,
        user_id=auth.user.id,
        api_key_id=auth.api_key.id,
        endpoint=str(request.url.path),
        method=request.method,
        status_code=200,
        ip_address=request.client.host if request.client else None,
    )

    # Add rate limit headers
    await _add_rate_limit_headers(response, auth)

    return {
        "items": businesses,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


@router.get(
    "/{business_id}",
    response_model=BusinessResponse,
)
async def get_business(
    request: Request,
    response: Response,
    business_id: uuid.UUID,
    auth: APIKeyAuth = Depends(api_key_auth),
    db: AsyncSession = Depends(get_db),
) -> Business:
    """Get a single business by ID.

    Args:
        business_id: The business UUID.

    Returns:
        Business record with rate limit headers.
    """
    result = await db.execute(
        select(Business).where(Business.id == business_id)
    )
    business = result.scalar_one_or_none()

    if business is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found",
        )

    # Log the request
    await log_api_request(
        db=db,
        user_id=auth.user.id,
        api_key_id=auth.api_key.id,
        endpoint=str(request.url.path),
        method=request.method,
        status_code=200,
        ip_address=request.client.host if request.client else None,
    )

    # Add rate limit headers
    await _add_rate_limit_headers(response, auth)

    return business


@router.get(
    "/search/query",
    response_model=BusinessSearchResponse,
)
async def search_businesses(
    request: Request,
    response: Response,
    auth: APIKeyAuth = Depends(api_key_auth),
    db: AsyncSession = Depends(get_db),
    q: str = Query(..., min_length=1, max_length=255, description="Search query"),
    state: str | None = Query(None, max_length=10),
    city: str | None = Query(None, max_length=100),
    industry: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
) -> dict:
    """Full-text search across business fields.

    Searches across: business_name, description, city, state, industry.

    Query params:
        q: Search term (required).
        state: Optional state filter.
        city: Optional city filter.
        industry: Optional industry filter.
        page: Page number.
        limit: Items per page.

    Returns:
        Search results with rate limit headers.
    """
    search_pattern = f"%{q}%"

    # Build search query across multiple fields
    query = select(Business).where(
        text("""
            business_name ILIKE :pattern OR
            description ILIKE :pattern OR
            city ILIKE :pattern OR
            state ILIKE :pattern OR
            industry ILIKE :pattern
        """)
    )
    count_query = select(func.count(Business.id)).where(
        text("""
            business_name ILIKE :pattern OR
            description ILIKE :pattern OR
            city ILIKE :pattern OR
            state ILIKE :pattern OR
            industry ILIKE :pattern
        """)
    )

    params = {"pattern": search_pattern}

    # Apply additional filters
    if state:
        query = query.where(Business.state.ilike(state))
        count_query = count_query.where(Business.state.ilike(state))
    if city:
        query = query.where(Business.city.ilike(f"%{city}%"))
        count_query = count_query.where(Business.city.ilike(f"%{city}%"))
    if industry:
        query = query.where(Business.industry.ilike(f"%{industry}%"))
        count_query = count_query.where(Business.industry.ilike(f"%{industry}%"))

    # Get total count
    result = await db.execute(count_query, params)
    total = result.scalar() or 0

    # Apply pagination
    offset = (page - 1) * limit
    query = query.offset(offset).limit(limit)

    result = await db.execute(query, params)
    businesses = list(result.scalars().all())

    pages = (total + limit - 1) // limit if total > 0 else 1

    # Log the request
    await log_api_request(
        db=db,
        user_id=auth.user.id,
        api_key_id=auth.api_key.id,
        endpoint=str(request.url.path),
        method=request.method,
        status_code=200,
        ip_address=request.client.host if request.client else None,
    )

    # Add rate limit headers
    await _add_rate_limit_headers(response, auth)

    return {
        "items": businesses,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
        "query": q,
    }


@router.get(
    "/stats/summary",
    response_model=BusinessStatsResponse,
)
async def get_business_stats(
    request: Request,
    response: Response,
    auth: APIKeyAuth = Depends(api_key_auth),
    db: AsyncSession = Depends(get_db),
    state: str | None = Query(None, max_length=10),
    industry: str | None = Query(None, max_length=100),
    registration_date_from: date | None = Query(None),
    registration_date_to: date | None = Query(None),
) -> dict:
    """Get aggregate statistics about businesses.

    Returns counts by state, industry, and monthly registration trends.
    Optional filters narrow the dataset.

    Returns:
        Business statistics with rate limit headers.
    """
    # Base query for filtering
    base_where = []
    params = {}

    if state:
        base_where.append("state ILIKE :state")
        params["state"] = state
    if industry:
        base_where.append("industry ILIKE :industry")
        params["industry"] = f"%{industry}%"
    if registration_date_from:
        base_where.append("registration_date >= :date_from")
        params["date_from"] = registration_date_from
    if registration_date_to:
        base_where.append("registration_date <= :date_to")
        params["date_to"] = registration_date_to

    where_clause = " AND ".join(base_where) if base_where else "1=1"

    # Total count
    total_result = await db.execute(
        text(f"SELECT COUNT(*) FROM businesses WHERE {where_clause}"),
        params,
    )
    total = total_result.scalar() or 0

    # Count by state (top 20)
    state_result = await db.execute(
        text(f"""
            SELECT state, COUNT(*) as count
            FROM businesses
            WHERE {where_clause}
            GROUP BY state
            ORDER BY count DESC
            LIMIT 20
        """),
        params,
    )
    by_state = [
        StateCount(state=row[0], count=row[1])
        for row in state_result.all()
    ]

    # Count by industry (top 20)
    industry_result = await db.execute(
        text(f"""
            SELECT COALESCE(industry, 'Unknown') as ind, COUNT(*) as count
            FROM businesses
            WHERE {where_clause}
            GROUP BY industry
            ORDER BY count DESC
            LIMIT 20
        """),
        params,
    )
    by_industry = [
        IndustryCount(industry=row[0], count=row[1])
        for row in industry_result.all()
    ]

    # Monthly registration trends (last 12 months)
    monthly_result = await db.execute(
        text(f"""
            SELECT
                TO_CHAR(registration_date, 'YYYY-MM') as month,
                COUNT(*) as count
            FROM businesses
            WHERE {where_clause}
            GROUP BY TO_CHAR(registration_date, 'YYYY-MM')
            ORDER BY month DESC
            LIMIT 12
        """),
        params,
    )
    monthly_trends = [
        MonthlyTrend(month=row[0], count=row[1])
        for row in monthly_result.all()
    ]
    monthly_trends.reverse()  # Oldest first

    # Log the request
    await log_api_request(
        db=db,
        user_id=auth.user.id,
        api_key_id=auth.api_key.id,
        endpoint=str(request.url.path),
        method=request.method,
        status_code=200,
        ip_address=request.client.host if request.client else None,
    )

    # Add rate limit headers
    await _add_rate_limit_headers(response, auth)

    return {
        "total_businesses": total,
        "by_state": by_state,
        "by_industry": by_industry,
        "monthly_trends": monthly_trends,
    }
