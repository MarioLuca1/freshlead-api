"""OpenCorporates API scraper for FreshLead API pipeline.

Fetches newly registered companies from the OpenCorporates REST API (v0.4),
the largest open database of companies in the world.  The free tier provides
500 API calls/day which is sufficient for incremental daily collection.

Environment variable:
    OPENCORPORATES_API_KEY — optional API key for higher rate limits.

Reference:
    https://api.opencorporates.com/documentation/API-Reference
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration constants
# ---------------------------------------------------------------------------

API_BASE_URL: str = "https://api.opencorporates.com/v0.4/companies/search"
API_KEY: str | None = os.getenv("OPENCORPORATES_API_KEY")

# Free tier: 500 calls/day = ~1 call every 173s max, but we use a conservative
# delay to stay well under the limit and be polite to the service.
RATE_LIMIT_DELAY_SECONDS: float = 2.5
REQUEST_TIMEOUT_SECONDS: float = 30.0
DEFAULT_PER_PAGE: int = 30  # OpenCorporates default; max 100 for paid plans
MAX_PAGES_PER_RUN: int = 15  # Hard cap to stay within daily limits

# US state jurisdiction codes accepted by OpenCorporates
US_STATE_JURISDICTIONS: dict[str, str] = {
    "us_ca": "CA",
    "us_tx": "TX",
    "us_fl": "FL",
    "us_ny": "NY",
    "us_de": "DE",
    "us_il": "IL",
    "us_pa": "PA",
    "us_oh": "OH",
    "us_ga": "GA",
    "us_nc": "NC",
    "us_mi": "MI",
    "us_nj": "NJ",
    "us_va": "VA",
    "us_wa": "WA",
    "us_az": "AZ",
    "us_ma": "MA",
    "us_tn": "TN",
    "us_in": "IN",
    "us_mo": "MO",
    "us_md": "MD",
}

# Entity-type normalisation map
_ENTITY_TYPE_MAP: dict[str, str] = {
    "llc": "LLC",
    "limited liability company": "LLC",
    "corp": "Corporation",
    "corporation": "Corporation",
    "inc": "Corporation",
    "incorporated": "Corporation",
    "ltd": "Limited Company",
    "limited": "Limited Company",
    "lp": "Limited Partnership",
    "limited partnership": "Limited Partnership",
    "llp": "Limited Liability Partnership",
    "plc": "Public Limited Company",
    "sole proprietorship": "Sole Proprietorship",
}


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class OpenCorporatesAPIError(Exception):
    """Raised when the OpenCorporates API returns an error response."""


class OpenCorporatesRateLimitError(OpenCorporatesAPIError):
    """Raised when the API rate limit has been exceeded."""


# ---------------------------------------------------------------------------
# Async HTTP helpers
# ---------------------------------------------------------------------------


@retry(
    retry=retry_if_exception_type((ConnectionError, TimeoutError, asyncio.TimeoutError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
async def _async_fetch(
    client: Any,
    url: str,
    params: dict[str, Any],
    timeout: float = REQUEST_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Execute an async HTTP GET with automatic retries.

    Args:
        client: An ``httpx.AsyncClient`` instance.
        url: Target URL.
        params: Query-string parameters.
        timeout: Request timeout in seconds.

    Returns:
        Parsed JSON response body.

    Raises:
        OpenCorporatesRateLimitError: On HTTP 429.
        OpenCorporatesAPIError: On non-2xx HTTP responses.
        ConnectionError: On transient network errors (retried).
        asyncio.TimeoutError: On request timeout (retried).
    """
    import httpx  # lazy import — graceful degradation if not installed

    logger.debug("GET %s params=%s", url, {k: v for k, v in params.items() if k != "api_token"})

    try:
        response = await client.get(url, params=params, timeout=timeout)
    except httpx.ConnectError as exc:
        logger.warning("Connection error to %s: %s", url, exc)
        raise ConnectionError(f"Failed to connect to {url}: {exc}") from exc
    except httpx.TimeoutException as exc:
        logger.warning("Timeout fetching %s: %s", url, exc)
        raise asyncio.TimeoutError(f"Timeout fetching {url}: {exc}") from exc

    if response.status_code == 429:
        logger.error("OpenCorporates rate limit exceeded (HTTP 429)")
        raise OpenCorporatesRateLimitError("Rate limit exceeded — back off and retry later.")

    if response.status_code == 401:
        logger.error("OpenCorporates API authentication failed (HTTP 401)")
        raise OpenCorporatesAPIError("Invalid or missing API key.")

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.error("OpenCorporates HTTP %s: %s", response.status_code, response.text[:500])
        raise OpenCorporatesAPIError(
            f"HTTP {response.status_code} from OpenCorporates API"
        ) from exc

    return response.json()


# ---------------------------------------------------------------------------
# Scraper class
# ---------------------------------------------------------------------------


class OpenCorporatesScraper:
    """Async scraper for the OpenCorporates companies API.

    Collects newly-registered business records from one or more US-state
    jurisdictions, normalises the payload to the ``BusinessCreate`` schema,
    and returns a list of structured dicts ready for database insertion.

    Usage::

        scraper = OpenCorporatesScraper(jurisdictions=["us_de", "us_ca"])
        records = await scraper.run()   # list[dict]  (Business-compatible)

    The scraper automatically paginates through API results, sleeps between
    requests to respect the free-tier rate limit, and retries on transient
    network failures.
    """

    name: str = "opencorporates"
    source_url: str = "https://api.opencorporates.com"
    data_source_label: str = "opencorporates_api"

    def __init__(
        self,
        jurisdictions: Optional[list[str]] = None,
        lookback_days: int = 7,
        api_key: str | None = None,
        per_page: int = DEFAULT_PER_PAGE,
        max_pages: int = MAX_PAGES_PER_RUN,
        rate_limit_delay: float = RATE_LIMIT_DELAY_SECONDS,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        """Initialise the scraper.

        Args:
            jurisdictions: List of OpenCorporates jurisdiction codes to scrape.
                Defaults to the five most popular US incorporation states.
            lookback_days: Number of days back from today to query for new
                registrations (default 7).
            api_key: OpenCorporates API token.  Falls back to the
                ``OPENCORPORATES_API_KEY`` env var.
            per_page: Results per page (max 100 on paid plans; 30 default).
            max_pages: Maximum pages to fetch *per jurisdiction* in a single
                run to avoid exhausting the daily quota.
            rate_limit_delay: Seconds to sleep between consecutive requests.
            timeout: HTTP request timeout in seconds.
        """
        self.jurisdictions = jurisdictions or ["us_de", "us_ca", "us_tx", "us_fl", "us_ny"]
        self.lookback_days = lookback_days
        self.api_key = api_key or API_KEY
        self.per_page = per_page
        self.max_pages = max_pages
        self.rate_limit_delay = rate_limit_delay
        self.timeout = timeout
        self._api_calls_made: int = 0
        self.logger = logging.getLogger(f"{__name__}.OpenCorporatesScraper")

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def _build_date_range_query(self) -> str:
        """Return an OpenCorporates date-range query string.

        Uses the ``creation_date:YYYY-MM-DD..YYYY-MM-DD`` syntax supported by
        the search endpoint.

        Returns:
            A query fragment like ``creation_date:2024-06-01..2024-06-08``.
        """
        end_date = date.today()
        start_date = end_date - timedelta(days=self.lookback_days)
        return f"creation_date:{start_date.isoformat()}..{end_date.isoformat()}"

    @staticmethod
    def _normalise_entity_type(oc_type: str | None) -> str:
        """Map an OpenCorporates company-type string to our schema.

        Args:
            oc_type: Raw company type from the API.

        Returns:
            Normalised entity type string.
        """
        if not oc_type:
            return "Unknown"
        cleaned = oc_type.lower().strip()
        return _ENTITY_TYPE_MAP.get(cleaned, oc_type.title())

    @staticmethod
    def _parse_oc_date(date_str: str | None) -> date | None:
        """Parse an ISO-8601 date string returned by OpenCorporates.

        Args:
            date_str: Date string, typically ``YYYY-MM-DD``.

        Returns:
            A ``date`` object or *None* if unparseable.
        """
        if not date_str:
            return None
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                return datetime.strptime(date_str, fmt).date()
            except ValueError:
                continue
        logger.warning("Unable to parse OpenCorporates date: %s", date_str)
        return None

    # ------------------------------------------------------------------
    # Data mapping
    # ------------------------------------------------------------------

    def _map_record(self, company: dict[str, Any], state_code: str) -> dict[str, Any] | None:
        """Transform a single OpenCorporates company payload into our schema.

        Args:
            company: The ``company`` object from the API response.
            state_code: Two-letter US state abbreviation (e.g. "DE").

        Returns:
            A ``BusinessCreate``-compatible dict, or *None* if the record
            cannot be mapped (missing required fields).
        """
        try:
            oc_data = company.get("company", company)  # handle nested vs flat
        except AttributeError:
            oc_data = company

        name = (oc_data.get("name") or "").strip()
        company_number = (oc_data.get("company_number") or "").strip()
        oc_type = oc_data.get("company_type")
        created_at = oc_data.get("created_at") or oc_data.get("incorporation_date")

        # --- Address parsing ---
        registered_address = oc_data.get("registered_address", {})
        if isinstance(registered_address, str):
            registered_address = {}

        street_address = registered_address.get("street_address") or ""
        if not street_address:
            # Fallback: try to build address from components
            parts = [
                registered_address.get("premises", ""),
                registered_address.get("address_line_1", ""),
                registered_address.get("address_line_2", ""),
            ]
            street_address = ", ".join(p for p in parts if p)

        if not street_address:
            # Use the state's capital city as a placeholder address when missing
            street_address = "Registered Agent Office"

        city = registered_address.get("locality") or registered_address.get("city") or "Unknown"
        oc_state = registered_address.get("region") or state_code
        postal_code = registered_address.get("postal_code") or "00000"

        registration_date = self._parse_oc_date(created_at)
        if registration_date is None:
            self.logger.debug("Skipping record without parseable date: %s", name)
            return None

        # Build description from any available fields
        description_parts: list[str] = []
        oc_industry = oc_data.get("industry_codes", [])
        if oc_industry and isinstance(oc_industry, list):
            first_ind = oc_industry[0]
            if isinstance(first_ind, dict):
                description_parts.append(first_ind.get("description", ""))
        if oc_data.get("homepage"):
            description_parts.append(f"Website: {oc_data['homepage']}")
        description = " | ".join(p for p in description_parts if p) or None

        record: dict[str, Any] = {
            "business_name": name,
            "registration_number": company_number or f"OC_{oc_data.get('opencorporates_url', '').split('/')[-1] or 'unknown'}",
            "registration_date": registration_date,
            "status": "active" if not oc_data.get("dissolution_date") else "inactive",
            "entity_type": self._normalise_entity_type(oc_type),
            "naics_code": None,
            "industry": None,
            "description": description,
            "address_line1": street_address or "See Registered Address",
            "address_line2": None,
            "city": city,
            "state": oc_state,
            "zip_code": postal_code,
            "country": "US",
            "phone": None,
            "email": None,
            "website": oc_data.get("homepage") or None,
            "employee_count_range": None,
            "annual_revenue_range": None,
            "latitude": None,
            "longitude": None,
            "data_source": self.data_source_label,
            "confidence_score": 0.85,
        }

        return record

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    @staticmethod
    def validate(record: dict[str, Any]) -> bool:
        """Ensure *record* has the minimum required fields.

        Args:
            record: A parsed business dict.

        Returns:
            ``True`` when the record is valid enough to persist.
        """
        required_fields = [
            "business_name",
            "registration_number",
            "registration_date",
            "entity_type",
            "address_line1",
            "city",
            "state",
            "zip_code",
            "data_source",
        ]
        return all(record.get(field) for field in required_fields)

    # ------------------------------------------------------------------
    # Core scraping logic
    # ------------------------------------------------------------------

    async def _fetch_page(
        self,
        client: Any,
        jurisdiction: str,
        query: str,
        page: int,
    ) -> list[dict[str, Any]]:
        """Fetch a single page of results from the OpenCorporates API.

        Args:
            client: ``httpx.AsyncClient`` instance.
            jurisdiction: OpenCorporates jurisdiction code.
            query: Full search query string (includes date range).
            page: Page number (1-based).

        Returns:
            List of raw company dicts from the response.
        """
        params: dict[str, Any] = {
            "q": query,
            "jurisdiction_code": jurisdiction,
            "per_page": self.per_page,
            "page": page,
            "order": "created_at",
        }
        if self.api_key:
            params["api_token"] = self.api_key

        data = await _async_fetch(client, API_BASE_URL, params, self.timeout)
        self._api_calls_made += 1

        results = data.get("results", {})
        companies = results.get("companies", [])

        # Log pagination info for observability
        total_pages = results.get("total_pages")
        total_count = results.get("total_count")
        self.logger.debug(
            "Jurisdiction %s page %d/%s: %d companies (total %s)",
            jurisdiction,
            page,
            total_pages or "?",
            len(companies),
            total_count or "?",
        )

        return companies

    async def _scrape_jurisdiction(
        self,
        client: Any,
        jurisdiction: str,
    ) -> list[dict[str, Any]]:
        """Scrape all pages for a single jurisdiction.

        Args:
            client: ``httpx.AsyncClient`` instance.
            jurisdiction: OpenCorporates jurisdiction code.

        Returns:
            List of validated business dicts.
        """
        query = self._build_date_range_query()
        state_code = US_STATE_JURISDICTIONS.get(jurisdiction, jurisdiction.split("_")[-1].upper())

        self.logger.info(
            "[%s] Scraping jurisdiction %s (state=%s) query=%s",
            self.name,
            jurisdiction,
            state_code,
            query,
        )

        all_valid: list[dict[str, Any]] = []
        page = 1

        while page <= self.max_pages:
            try:
                companies = await self._fetch_page(client, jurisdiction, query, page)
            except OpenCorporatesRateLimitError:
                self.logger.warning("Rate limit hit after %d calls — stopping.", self._api_calls_made)
                break
            except OpenCorporatesAPIError as exc:
                self.logger.error("API error for %s page %d: %s", jurisdiction, page, exc)
                break
            except Exception as exc:
                self.logger.exception("Unexpected error for %s page %d: %s", jurisdiction, page, exc)
                break

            if not companies:
                self.logger.debug("No more results for %s at page %d", jurisdiction, page)
                break

            # Map and validate each company record
            for company in companies:
                try:
                    mapped = self._map_record(company, state_code)
                    if mapped and self.validate(mapped):
                        all_valid.append(mapped)
                    elif mapped:
                        self.logger.debug("Record failed validation: %s", mapped.get("business_name"))
                except Exception as exc:
                    self.logger.warning("Error mapping record: %s", exc)
                    continue

            # Stop if we got fewer results than the page size (last page)
            if len(companies) < self.per_page:
                break

            page += 1
            await asyncio.sleep(self.rate_limit_delay)

        self.logger.info(
            "[%s] Jurisdiction %s: %d valid records (API calls: %d)",
            self.name,
            jurisdiction,
            len(all_valid),
            self._api_calls_made,
        )
        return all_valid

    # ------------------------------------------------------------------
    # Public entry-point
    # ------------------------------------------------------------------

    async def run(self) -> list[dict[str, Any]]:
        """Execute the full OpenCorporates scrape across all jurisdictions.

        This is the primary async entry-point.  It iterates over every
        configured jurisdiction, paginates through results, maps each record
        to the ``Business`` schema, validates it, and returns the aggregated
        list.

        Returns:
            List of validated, structured business dicts.
        """
        self.logger.info(
            "[%s] Starting scrape — jurisdictions=%s lookback=%dd max_pages=%d",
            self.name,
            self.jurisdictions,
            self.lookback_days,
            self.max_pages,
        )

        try:
            import httpx
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "The 'httpx' package is required for OpenCorporatesScraper. "
                "Install it with: pip install httpx"
            ) from exc

        all_records: list[dict[str, Any]] = []

        async with httpx.AsyncClient() as client:
            for jurisdiction in self.jurisdictions:
                try:
                    records = await self._scrape_jurisdiction(client, jurisdiction)
                    all_records.extend(records)
                except Exception as exc:
                    self.logger.error(
                        "[%s] Failed to scrape jurisdiction %s: %s",
                        self.name,
                        jurisdiction,
                        exc,
                    )
                    # Continue with next jurisdiction — don't let one failure
                    # kill the entire run.
                    continue

                # Politeness delay between jurisdictions
                await asyncio.sleep(self.rate_limit_delay)

        self.logger.info(
            "[%s] Completed: %d total valid records from %d jurisdictions (API calls: %d)",
            self.name,
            len(all_records),
            len(self.jurisdictions),
            self._api_calls_made,
        )
        return all_records

    # ------------------------------------------------------------------
    # Sync compatibility shim for BaseScraper-based registry
    # ------------------------------------------------------------------

    def run_sync(self) -> list[dict[str, Any]]:
        """Synchronous wrapper around :meth:`run` for registry compatibility.

        The ``ScraperRegistry`` calls ``scraper.run()`` synchronously.  This
        method bridges the gap by running the async event loop inline.

        Returns:
            List of validated business dicts.
        """
        try:
            loop = asyncio.get_running_loop()
            # If we are already inside an event loop (e.g. Celery + async worker),
            # we cannot call run_until_future; schedule as a task instead.
            import nest_asyncio  # type: ignore[import-untyped]

            nest_asyncio.apply()
            return loop.run_until_complete(self.run())
        except RuntimeError:
            # No running loop — safe to create one
            return asyncio.run(self.run())
        except ImportError:
            return asyncio.run(self.run())


# ---------------------------------------------------------------------------
# Convenience function for Celery tasks
# ---------------------------------------------------------------------------


async def scrape_opencorporates(
    jurisdictions: list[str] | None = None,
    lookback_days: int = 7,
) -> list[dict[str, Any]]:
    """High-level async helper used by Celery tasks.

    Args:
        jurisdictions: Override the default jurisdiction list.
        lookback_days: Override the default lookback window.

    Returns:
        List of validated business dicts ready for storage.
    """
    scraper = OpenCorporatesScraper(
        jurisdictions=jurisdictions,
        lookback_days=lookback_days,
    )
    return await scraper.run()
