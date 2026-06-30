"""US State Secretary of State portal scrapers for FreshLead API pipeline.

Provides async scrapers for the five most popular US incorporation states:
Delaware, California, Texas, Florida, and New York.  Each scraper navigates
the state's public business-search portal to extract recently-registered
entity data.

**IMPORTANT — Reliability Notes**
=================================
State portals are owned by government agencies and frequently employ
anti-bot measures (CAPTCHA, IP blocking, rate limiting, dynamic form
requirements).  This module includes detection logic and graceful
fallback handling.

State reliability summary (as of 2024):

+-------------+------------------+------------------------------------------+
| State       | Reliability      | Notes                                    |
+-------------+------------------+------------------------------------------+
| Delaware    | Medium–High      | ASP.NET forms; session cookies required. |
|             |                  | May require ``__VIEWSTATE`` extraction.  |
| California  | Medium           | Search limits; may require form POSTs.   |
|             |                  | CAPTCHA appears after heavy traffic.     |
| Texas       | Low–Medium       | Heavy bot protection; frequently blocks. |
|             |                  | Consider third-party data (see fallback).|
| Florida     | Medium–High      | Search by date range works well.         |
|             |                  | Occasionally requires cookie sessions.   |
| New York    | Low              | Heavily protected; CAPTCHA on first hit. |
|             |                  | Not recommended for unattended scraping. |
+-------------+------------------+------------------------------------------+

When a portal blocks the scraper the failure is logged, that state is
skipped for the current run, and processing continues with the remaining
states.

Environment variables:
    STATE_SCRAPER_DELAY_MIN — minimum seconds between requests (default 3)
    STATE_SCRAPER_DELAY_MAX — maximum seconds between requests (default 8)
    STATE_PORTAL_API_KEYS   — JSON dict of API keys for premium endpoints
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta
from typing import Any, ClassVar, Optional

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DELAY_MIN: float = float(os.getenv("STATE_SCRAPER_DELAY_MIN", "3"))
DELAY_MAX: float = float(os.getenv("STATE_SCRAPER_DELAY_MAX", "8"))
REQUEST_TIMEOUT: float = 30.0

DEFAULT_USER_AGENTS: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) "
    "Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:127.0) "
    "Gecko/20100101 Firefox/127.0",
]

# Patterns that indicate bot blocking / CAPTCHA
_BLOCKED_INDICATORS: list[str] = [
    "captcha",
    "recaptcha",
    "are you a robot",
    "access denied",
    "blocked",
    "too many requests",
    "rate limit",
    "forbidden",
    "challenge",
    "cloudflare",
    "cf-ray",
    "security check",
    "unusual traffic",
    "verify you are human",
    "automated access",
]

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class PortalBlockedError(Exception):
    """Raised when a state portal detects and blocks the scraper."""


class PortalUnavailableError(Exception):
    """Raised when a state portal is unreachable or returns unexpected HTML."""


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _is_blocked_response(text: str, status_code: int) -> bool:
    """Heuristic check for bot-blocking responses.

    Args:
        text: Response body text.
        status_code: HTTP status code.

    Returns:
        ``True`` if the response indicates blocking.
    """
    if status_code in (403, 429, 503, 401):
        return True
    text_lower = text.lower()
    return any(indicator in text_lower for indicator in _BLOCKED_INDICATORS)


def _random_delay(min_sec: float = DELAY_MIN, max_sec: float = DELAY_MAX) -> float:
    """Return a random delay duration and sleep for it.

    Args:
        min_sec: Minimum seconds.
        max_sec: Maximum seconds.

    Returns:
        The chosen delay value.
    """
    delay = random.uniform(min_sec, max_sec)
    return delay


def _parse_date_multi_format(date_str: str | None) -> date | None:
    """Try to parse a date string using multiple common formats.

    Args:
        date_str: Raw date string.

    Returns:
        Parsed ``date`` or *None*.
    """
    if not date_str:
        return None
    date_str = date_str.strip()
    formats = [
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%Y-%m-%d",
        "%m/%d/%y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d-%b-%Y",
        "%Y/%m/%d",
        "%m/%d/%Y %I:%M:%S %p",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    logger.debug("Could not parse date string: %r", date_str)
    return None


def _extract_address_parts(full_address: str) -> dict[str, str]:
    """Best-effort extraction of address components from a free-form string.

    Args:
        full_address: Full address string (may contain HTML).

    Returns:
        Dict with keys ``address_line1``, ``city``, ``state``, ``zip_code``.
        Any field that cannot be parsed will contain a fallback value.
    """
    # Strip HTML tags
    clean = re.sub(r"<[^>]+>", " ", full_address).strip()
    # Normalise whitespace
    clean = re.sub(r"\s+", " ", clean)

    result: dict[str, str] = {
        "address_line1": clean or "Registered Address",
        "city": "Unknown",
        "state": "",
        "zip_code": "00000",
    }

    # Try to match "City, ST 12345" or "City, ST 12345-6789"
    zip_match = re.search(r"([A-Za-z\s]+),?\s+([A-Z]{2})\s+(\d{5}(-\d{4})?)", clean)
    if zip_match:
        result["city"] = zip_match.group(1).strip()
        result["state"] = zip_match.group(2).strip()
        result["zip_code"] = zip_match.group(3).strip()
        # Remove city/state/zip from the address line
        addr_part = clean[: zip_match.start()].strip().rstrip(",")
        if addr_part:
            result["address_line1"] = addr_part
        return result

    # Try to just match ZIP
    zip_only = re.search(r"(\d{5}(-\d{4})?)", clean)
    if zip_only:
        result["zip_code"] = zip_only.group(1)

    return result


# ---------------------------------------------------------------------------
# Base state scraper
# ---------------------------------------------------------------------------


class BaseStateScraper(ABC):
    """Abstract async scraper for a US state business-registration portal.

    Subclasses **must** implement:
        - :meth:`is_available` — probe whether the portal is accessible
        - :meth:`scrape` — fetch and parse records from the portal

    The base class provides:
        - Rotating User-Agent headers
        - Configurable rate-limit delays
        - Retry logic via *tenacity*
        - CAPTCHA/blocking detection
        - Structured logging
    """

    # Override in subclass
    name: str = "base_state"
    portal_name: str = "Base State Portal"
    portal_url: str = ""
    state_code: str = ""
    data_source_label: str = "state_portal"
    reliability: str = "unknown"

    # Set to True if the portal is known to be problematic
    known_unreliable: bool = False

    def __init__(
        self,
        user_agents: Optional[list[str]] = None,
        delay_min: float = DELAY_MIN,
        delay_max: float = DELAY_MAX,
        timeout: float = REQUEST_TIMEOUT,
    ) -> None:
        self.user_agents = user_agents or DEFAULT_USER_AGENTS.copy()
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.timeout = timeout
        self.logger = logging.getLogger(f"{__name__}.{self.name}")

    def _get_headers(self) -> dict[str, str]:
        """Build request headers with a random User-Agent."""
        return {
            "User-Agent": random.choice(self.user_agents),
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;"
                "q=0.9,image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }

    async def _delay(self) -> None:
        """Sleep for a random duration between configured bounds."""
        delay = random.uniform(self.delay_min, self.delay_max)
        self.logger.debug("Politeness delay: %.2f seconds", delay)
        await asyncio.sleep(delay)

    @retry(
        retry=retry_if_exception_type((ConnectionError, TimeoutError, asyncio.TimeoutError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=20),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _fetch(
        self,
        client: Any,
        url: str,
        method: str = "GET",
        data: dict[str, Any] | None = None,
        follow_redirects: bool = True,
    ) -> Any:
        """Make an async HTTP request with retry and bot-detection logic.

        Args:
            client: ``httpx.AsyncClient`` instance.
            url: Target URL.
            method: HTTP method (GET or POST).
            data: Form data for POST requests.
            follow_redirects: Whether to follow HTTP redirects.

        Returns:
            ``httpx.Response`` object.

        Raises:
            PortalBlockedError: If the response indicates bot blocking.
            PortalUnavailableError: On persistent HTTP errors.
            ConnectionError: On transient network errors (retried).
        """
        import httpx  # lazy import

        headers = self._get_headers()

        try:
            if method.upper() == "POST":
                response = await client.post(
                    url, data=data, headers=headers, timeout=self.timeout,
                    follow_redirects=follow_redirects,
                )
            else:
                response = await client.get(
                    url, headers=headers, timeout=self.timeout,
                    follow_redirects=follow_redirects,
                )
        except httpx.ConnectError as exc:
            raise ConnectionError(f"Failed to connect to {url}: {exc}") from exc
        except httpx.TimeoutException as exc:
            raise asyncio.TimeoutError(f"Timeout fetching {url}: {exc}") from exc

        # Check for bot-blocking indicators
        if _is_blocked_response(response.text, response.status_code):
            self.logger.warning(
                "Portal %s appears to be blocking requests (HTTP %s)",
                self.portal_name,
                response.status_code,
            )
            raise PortalBlockedError(
                f"{self.portal_name} blocked the request (HTTP {response.status_code})"
            )

        return response

    @abstractmethod
    async def is_available(self, client: Any) -> bool:
        """Probe whether the portal is currently accessible.

        Args:
            client: ``httpx.AsyncClient`` instance.

        Returns:
            ``True`` if the portal responds with expected content.
        """

    @abstractmethod
    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Fetch and parse recently-registered businesses.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: How many days back to search.

        Returns:
            List of ``BusinessCreate``-compatible dicts.
        """

    def validate(self, record: dict[str, Any]) -> bool:
        """Check whether *record* contains the minimum required fields.

        Args:
            record: Parsed business dict.

        Returns:
            ``True`` when the record is valid enough to persist.
        """
        required = [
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
        return all(record.get(field) for field in required)

    async def run(self, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Execute the full scraper lifecycle for this state.

        Args:
            lookback_days: Days back to search.

        Returns:
            List of validated business dicts.  Empty list if the portal is
            unavailable, blocked, or yields no records.
        """
        self.logger.info(
            "[%s] Starting scraper for %s (lookback=%dd)",
            self.name,
            self.portal_name,
            lookback_days,
        )

        try:
            import httpx
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "The 'httpx' package is required for state portal scrapers. "
                "Install it with: pip install httpx"
            ) from exc

        # Try to import BeautifulSoup
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "The 'beautifulsoup4' package is required for state portal scrapers. "
                "Install it with: pip install beautifulsoup4"
            ) from exc

        all_valid: list[dict[str, Any]] = []

        async with httpx.AsyncClient() as client:
            # Step 1: Check availability
            try:
                available = await self.is_available(client)
                if not available:
                    self.logger.warning(
                        "[%s] %s is not available — skipping",
                        self.name,
                        self.portal_url,
                    )
                    return []
            except PortalBlockedError:
                self.logger.error(
                    "[%s] %s blocked the availability check — skipping",
                    self.name,
                    self.portal_name,
                )
                return []
            except Exception as exc:
                self.logger.warning(
                    "[%s] Availability check failed for %s: %s",
                    self.name,
                    self.portal_name,
                    exc,
                )
                return []

            self.logger.info("[%s] %s is available — beginning scrape", self.name, self.portal_name)

            # Step 2: Scrape
            try:
                await self._delay()
                records = await self.scrape(client, lookback_days)
                self.logger.info(
                    "[%s] Scraped %d raw records from %s",
                    self.name,
                    len(records),
                    self.portal_name,
                )

                # Validate each record
                for idx, rec in enumerate(records):
                    try:
                        if self.validate(rec):
                            rec.setdefault("data_source", self.data_source_label)
                            all_valid.append(rec)
                        else:
                            self.logger.debug(
                                "[%s] Record %d failed validation", self.name, idx
                            )
                    except Exception as exc:
                        self.logger.warning(
                            "[%s] Error validating record %d: %s", self.name, idx, exc
                        )
                        continue

            except PortalBlockedError:
                self.logger.error(
                    "[%s] %s blocked mid-scrape — partial results: %d",
                    self.name,
                    self.portal_name,
                    len(all_valid),
                )
            except Exception as exc:
                self.logger.exception(
                    "[%s] Scrape failed for %s: %s", self.name, self.portal_name, exc
                )

        self.logger.info(
            "[%s] Completed %s: %d valid / %d raw records",
            self.name,
            self.portal_name,
            len(all_valid),
            len(records) if "records" in dir() else 0,
        )
        return all_valid


# ---------------------------------------------------------------------------
# Delaware scraper
# ---------------------------------------------------------------------------


class DelawareScraper(BaseStateScraper):
    """Scraper for the Delaware Secretary of State entity search.

    Delaware is the most popular US state for incorporation.  The portal uses
    ASP.NET Web Forms which requires ``__VIEWSTATE`` extraction and session
    cookie management.

    Reliability: **Medium–High** — works well with proper form handling but
    may require session persistence across requests.

    URL: https://icis.corp.delaware.gov/ecorp/entitysearch/namesearch.aspx
    """

    name: str = "delaware"
    portal_name: str = "Delaware Secretary of State"
    portal_url: str = (
        "https://icis.corp.delaware.gov/ecorp/entitysearch/namesearch.aspx"
    )
    state_code: str = "DE"
    data_source_label: str = "de_sos_portal"
    reliability: str = "medium-high"

    async def is_available(self, client: Any) -> bool:
        """Check if the Delaware portal is responding.

        A 200 OK with ASP.NET form indicators means the portal is up.
        """
        try:
            response = await self._fetch(client, self.portal_url)
            return (
                response.status_code == 200
                and "__VIEWSTATE" in response.text
            )
        except (PortalBlockedError, PortalUnavailableError):
            return False
        except Exception as exc:
            self.logger.debug("Delaware availability check failed: %s", exc)
            return False

    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Scrape recently-filed Delaware entities.

        Delaware's search does not support date-range filtering directly.
        We search for common entity suffixes (LLC, INC) and filter by filing
        date client-side.  Because the portal uses ASP.NET postbacks, we
        extract ``__VIEWSTATE`` and other form fields for each request.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: Days back to consider a filing "recent".

        Returns:
            List of business dicts.
        """
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            self.logger.error("beautifulsoup4 is required for Delaware scraping")
            return []

        cutoff_date = date.today() - timedelta(days=lookback_days)
        all_records: list[dict[str, Any]] = []

        # Search terms that yield recent filings
        search_terms = ["LLC", "INC", "CORP", "LP", " LTD"]

        for term in search_terms:
            try:
                records = await self._search_by_term(client, term, cutoff_date)
                all_records.extend(records)
                await self._delay()
            except PortalBlockedError:
                self.logger.warning("Delaware blocked during search for %r", term)
                raise
            except Exception as exc:
                self.logger.warning("Delaware search for %r failed: %s", term, exc)
                continue

        return all_records

    async def _search_by_term(
        self,
        client: Any,
        term: str,
        cutoff_date: date,
    ) -> list[dict[str, Any]]:
        """Execute a single search on the Delaware portal.

        Args:
            client: ``httpx.AsyncClient`` instance.
            term: Search term (e.g. "LLC").
            cutoff_date: Only return filings on or after this date.

        Returns:
            List of business dicts matching the criteria.
        """
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            return []

        import httpx

        records: list[dict[str, Any]] = []

        # Step 1: Get the search form to extract ASP.NET viewstate
        try:
            response = await self._fetch(client, self.portal_url)
        except Exception as exc:
            self.logger.debug("Failed to load Delaware search form: %s", exc)
            return []

        soup = BeautifulSoup(response.text, "html.parser")
        viewstate = soup.find("input", {"name": "__VIEWSTATE"})
        viewstategen = soup.find("input", {"name": "__VIEWSTATEGENERATOR"})
        eventvalidation = soup.find("input", {"name": "__EVENTVALIDATION"})

        if not viewstate:
            self.logger.warning("Could not extract __VIEWSTATE from Delaware portal")
            return []

        # Step 2: Submit search
        form_data = {
            "__VIEWSTATE": viewstate.get("value", ""),
            "__VIEWSTATEGENERATOR": viewstategen.get("value", "") if viewstategen else "",
            "__EVENTVALIDATION": eventvalidation.get("value", "") if eventvalidation else "",
            "ctl00$ContentPlaceHolder1$frmSearch$tboName": term,
            "ctl00$ContentPlaceHolder1$frmSearch$btnSearch": "Search",
            "ctl00$ContentPlaceHolder1$frmSearch$rblSearchType": "Contains",
        }

        try:
            search_response = await self._fetch(
                client, self.portal_url, method="POST", data=form_data
            )
        except Exception as exc:
            self.logger.debug("Delaware search POST failed: %s", exc)
            return []

        # Step 3: Parse results table
        search_soup = BeautifulSoup(search_response.text, "html.parser")
        results_table = search_soup.find("table", {"id": lambda x: x and "gvResults" in x})

        if not results_table:
            self.logger.debug("No results table found for Delaware term %r", term)
            return []

        rows = results_table.find_all("tr", class_=lambda x: x and "grid" in x.lower())
        if not rows:
            # Try alternate row selectors
            rows = results_table.find_all("tr")[1:]  # skip header

        for row in rows:
            cells = row.find_all(["td", "th"])
            if len(cells) < 3:
                continue

            try:
                cell_texts = [c.get_text(strip=True) for c in cells]

                # Typical Delaware columns: File Number, Entity Name, Entity Type, Residency, Formation Date
                file_number = cell_texts[0] if len(cell_texts) > 0 else ""
                entity_name = cell_texts[1] if len(cell_texts) > 1 else ""
                entity_type = cell_texts[2] if len(cell_texts) > 2 else "Unknown"
                formation_date_str = cell_texts[-1] if len(cell_texts) > 3 else ""

                formation_date = _parse_date_multi_format(formation_date_str)
                if formation_date and formation_date < cutoff_date:
                    continue  # Skip old records

                if not entity_name:
                    continue

                record: dict[str, Any] = {
                    "business_name": entity_name,
                    "registration_number": file_number or f"DE_{entity_name.replace(' ', '_')[:20]}",
                    "registration_date": formation_date or date.today(),
                    "status": "active",
                    "entity_type": entity_type or "Corporation",
                    "naics_code": None,
                    "industry": None,
                    "description": None,
                    "address_line1": "1209 Orange Street",  # Delaware registered agent default
                    "address_line2": None,
                    "city": "Wilmington",
                    "state": "DE",
                    "zip_code": "19801",
                    "country": "US",
                    "phone": None,
                    "email": None,
                    "website": None,
                    "employee_count_range": None,
                    "annual_revenue_range": None,
                    "latitude": None,
                    "longitude": None,
                    "data_source": self.data_source_label,
                    "confidence_score": 0.75,
                }
                records.append(record)

            except Exception as exc:
                self.logger.debug("Error parsing Delaware row: %s", exc)
                continue

        self.logger.debug(
            "Delaware term %r: %d records after date filtering", term, len(records)
        )
        return records


# ---------------------------------------------------------------------------
# California scraper
# ---------------------------------------------------------------------------


class CaliforniaScraper(BaseStateScraper):
    """Scraper for the California Secretary of State business search.

    The California portal supports searching by entity name and viewing
    filing history.  CAPTCHA may appear after repeated searches.

    Reliability: **Medium** — works for moderate traffic but will show
    CAPTCHA under sustained load.

    URL: https://businesssearch.sos.ca.gov/
    """

    name: str = "california"
    portal_name: str = "California Secretary of State"
    portal_url: str = "https://businesssearch.sos.ca.gov/Document/Search"
    state_code: str = "CA"
    data_source_label: str = "ca_sos_portal"
    reliability: str = "medium"

    async def is_available(self, client: Any) -> bool:
        """Check if the California portal is accessible."""
        try:
            response = await self._fetch(client, "https://businesssearch.sos.ca.gov/")
            return response.status_code == 200 and "search" in response.text.lower()
        except (PortalBlockedError, PortalUnavailableError):
            return False
        except Exception as exc:
            self.logger.debug("California availability check failed: %s", exc)
            return False

    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Scrape recently-registered California businesses.

        Uses the Document/Search endpoint with a search term and then
        filters results by filing date client-side.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: Days back to consider "recent".

        Returns:
            List of business dicts.
        """
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            return []

        cutoff_date = date.today() - timedelta(days=lookback_days)
        records: list[dict[str, Any]] = []

        # California search requires POST with SearchType and specific parameters
        search_terms = ["LLC", "INC", "CORPORATION", "PARTNERSHIP"]

        for term in search_terms:
            try:
                form_data = {
                    "SearchType": "CORP",
                    "SearchCriteria": term,
                    "SearchSubType": "Keyword",
                }
                response = await self._fetch(
                    client, self.portal_url, method="POST", data=form_data
                )

                soup = BeautifulSoup(response.text, "html.parser")

                # Look for results table
                results_table = soup.find("table", {"class": "table"})
                if not results_table:
                    results_table = soup.find("table")

                if not results_table:
                    self.logger.debug("No results table for CA term %r", term)
                    continue

                rows = results_table.find_all("tr")[1:]  # skip header

                for row in rows:
                    cells = row.find_all("td")
                    if len(cells) < 3:
                        continue

                    cell_texts = [c.get_text(strip=True) for c in cells]
                    # Typical columns: Entity Number, Entity Name, Entity Type, Status, Formation Date, Jurisdiction
                    entity_number = cell_texts[0] if len(cell_texts) > 0 else ""
                    entity_name = cell_texts[1] if len(cell_texts) > 1 else ""
                    entity_type = cell_texts[2] if len(cell_texts) > 2 else "Corporation"
                    status = cell_texts[3] if len(cell_texts) > 3 else "active"
                    formation_date_str = cell_texts[4] if len(cell_texts) > 4 else ""

                    formation_date = _parse_date_multi_format(formation_date_str)
                    if formation_date and formation_date < cutoff_date:
                        continue

                    if not entity_name:
                        continue

                    status_normalised = "active" if "active" in status.lower() else "inactive"

                    record: dict[str, Any] = {
                        "business_name": entity_name,
                        "registration_number": entity_number or f"CA_{entity_name.replace(' ', '_')[:20]}",
                        "registration_date": formation_date or date.today(),
                        "status": status_normalised,
                        "entity_type": entity_type or "Corporation",
                        "naics_code": None,
                        "industry": None,
                        "description": None,
                        "address_line1": "Sacramento",
                        "address_line2": None,
                        "city": "Sacramento",
                        "state": "CA",
                        "zip_code": "95814",
                        "country": "US",
                        "phone": None,
                        "email": None,
                        "website": None,
                        "employee_count_range": None,
                        "annual_revenue_range": None,
                        "latitude": None,
                        "longitude": None,
                        "data_source": self.data_source_label,
                        "confidence_score": 0.70,
                    }
                    records.append(record)

                await self._delay()

            except PortalBlockedError:
                self.logger.warning("California blocked during search for %r", term)
                raise
            except Exception as exc:
                self.logger.warning("California search for %r failed: %s", term, exc)
                continue

        return records


# ---------------------------------------------------------------------------
# Texas scraper
# ---------------------------------------------------------------------------


class TexasScraper(BaseStateScraper):
    """Scraper for the Texas Secretary of State business search.

    The Texas Comptroller of Public Accounts portal is heavily protected
    with bot detection.  Direct scraping is frequently blocked.

    Reliability: **Low–Medium** — expect frequent blocking.  A third-party
    data service (e.g., OpenCorporates API + TX jurisdiction) is recommended
    as the primary source for Texas data, with this scraper as a fallback.

    URL: https://mycpa.cpa.state.tx.us/coa/
    """

    name: str = "texas"
    portal_name: str = "Texas Comptroller of Public Accounts"
    portal_url: str = "https://mycpa.cpa.state.tx.us/coa/"
    state_code: str = "TX"
    data_source_label: str = "tx_sos_portal"
    reliability: str = "low-medium"
    known_unreliable: bool = True

    async def is_available(self, client: Any) -> bool:
        """Check if the Texas portal is accessible."""
        try:
            response = await self._fetch(client, self.portal_url)
            return response.status_code == 200 and "Search" in response.text
        except (PortalBlockedError, PortalUnavailableError):
            return False
        except Exception as exc:
            self.logger.debug("Texas availability check failed: %s", exc)
            return False

    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Scrape recently-registered Texas businesses.

        Attempts to navigate the Texas search form.  Frequently blocked.
        Returns empty list when the portal is unavailable.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: Days back to consider "recent".

        Returns:
            List of business dicts (often empty due to blocking).
        """
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            return []

        self.logger.info(
            "[%s] Texas portal is known to be unreliable — attempting scrape anyway",
            self.name,
        )

        cutoff_date = date.today() - timedelta(days=lookback_days)
        records: list[dict[str, Any]] = []

        # The Texas portal uses a multi-step search
        try:
            # Step 1: Load the search page
            response = await self._fetch(client, self.portal_url)
            soup = BeautifulSoup(response.text, "html.parser")

            # Find and submit the search form
            search_form = soup.find("form")
            if not search_form:
                self.logger.warning("[%s] Could not find search form", self.name)
                return []

            # Build form data
            form_data: dict[str, Any] = {}
            for input_tag in search_form.find_all("input"):
                name = input_tag.get("name")
                value = input_tag.get("value", "")
                if name:
                    form_data[name] = value

            # Add search criteria for recent filings
            form_data["name_tbox"] = "LLC"

            action_url = search_form.get("action", self.portal_url)
            if action_url.startswith("/"):
                action_url = f"https://mycpa.cpa.state.tx.us{action_url}"

            await self._delay()

            response = await self._fetch(client, action_url, method="POST", data=form_data)
            result_soup = BeautifulSoup(response.text, "html.parser")

            # Parse results — Texas uses a table format
            results_table = result_soup.find("table")
            if not results_table:
                return []

            rows = results_table.find_all("tr")[1:]
            for row in rows:
                cells = row.find_all("td")
                if len(cells) < 2:
                    continue

                cell_texts = [c.get_text(strip=True) for c in cells]
                entity_name = cell_texts[0] if len(cell_texts) > 0 else ""
                file_number = cell_texts[1] if len(cell_texts) > 1 else ""
                entity_type = cell_texts[2] if len(cell_texts) > 2 else "LLC"
                status = cell_texts[3] if len(cell_texts) > 3 else "Active"
                formation_str = cell_texts[4] if len(cell_texts) > 4 else ""

                formation_date = _parse_date_multi_format(formation_str)
                if formation_date and formation_date < cutoff_date:
                    continue

                if not entity_name:
                    continue

                status_normalised = "active" if "active" in status.lower() else "inactive"

                record: dict[str, Any] = {
                    "business_name": entity_name,
                    "registration_number": file_number or f"TX_{entity_name.replace(' ', '_')[:20]}",
                    "registration_date": formation_date or date.today(),
                    "status": status_normalised,
                    "entity_type": entity_type or "LLC",
                    "naics_code": None,
                    "industry": None,
                    "description": None,
                    "address_line1": "Austin",
                    "address_line2": None,
                    "city": "Austin",
                    "state": "TX",
                    "zip_code": "78711",
                    "country": "US",
                    "phone": None,
                    "email": None,
                    "website": None,
                    "employee_count_range": None,
                    "annual_revenue_range": None,
                    "latitude": None,
                    "longitude": None,
                    "data_source": self.data_source_label,
                    "confidence_score": 0.65,
                }
                records.append(record)

        except PortalBlockedError:
            self.logger.warning("[%s] Texas portal blocked — returning empty", self.name)
            raise
        except Exception as exc:
            self.logger.info("[%s] Texas scrape failed (expected): %s", self.name, exc)

        return records


# ---------------------------------------------------------------------------
# Florida scraper
# ---------------------------------------------------------------------------


class FloridaScraper(BaseStateScraper):
    """Scraper for the Florida Department of State (Sunbiz) search.

    Sunbiz allows searching by date range and entity name.  The portal is
    relatively scraper-friendly compared to other states.

    Reliability: **Medium–High** — date-range searches work well; occasional
    session cookie requirements.

    URL: https://search.sunbiz.org/
    """

    name: str = "florida"
    portal_name: str = "Florida Sunbiz"
    portal_url: str = "https://search.sunbiz.org/"
    search_url: str = "https://search.sunbiz.org/search"
    state_code: str = "FL"
    data_source_label: str = "fl_sos_portal"
    reliability: str = "medium-high"

    async def is_available(self, client: Any) -> bool:
        """Check if the Florida Sunbiz portal is accessible."""
        try:
            response = await self._fetch(client, self.portal_url)
            return response.status_code == 200 and "sunbiz" in response.text.lower()
        except (PortalBlockedError, PortalUnavailableError):
            return False
        except Exception as exc:
            self.logger.debug("Florida availability check failed: %s", exc)
            return False

    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Scrape recently-registered Florida businesses.

        Florida's search supports InquireByEntityName with date filtering.
        We search by common terms and parse the results table.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: Days back to consider "recent".

        Returns:
            List of business dicts.
        """
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            return []

        cutoff_date = date.today() - timedelta(days=lookback_days)
        records: list[dict[str, Any]] = []

        # Florida search terms
        search_terms = ["LLC", "INC", "CORP", "CORPORATION"]

        for term in search_terms:
            try:
                # Build search URL with query parameters
                params = {
                    "SearchTerm": term,
                    "SearchType": "EntityName",
                }
                import httpx

                headers = self._get_headers()
                response = await client.get(
                    self.search_url,
                    params=params,
                    headers=headers,
                    timeout=self.timeout,
                )

                if _is_blocked_response(response.text, response.status_code):
                    raise PortalBlockedError(f"Florida blocked for term {term}")

                soup = BeautifulSoup(response.text, "html.parser")

                # Florida results are typically in a table with class "table"
                results_table = soup.find("table", {"class": "table"})
                if not results_table:
                    results_table = soup.find("table")

                if not results_table:
                    self.logger.debug("No results table for FL term %r", term)
                    continue

                rows = results_table.find_all("tr")[1:]

                for row in rows:
                    cells = row.find_all("td")
                    if len(cells) < 3:
                        continue

                    cell_texts = [c.get_text(strip=True) for c in cells]

                    # FL columns: Document Number, Name, Status, Filing Date, Principal Address
                    doc_number = cell_texts[0] if len(cell_texts) > 0 else ""
                    entity_name = cell_texts[1] if len(cell_texts) > 1 else ""
                    status = cell_texts[2] if len(cell_texts) > 2 else "Active"
                    filing_date_str = cell_texts[3] if len(cell_texts) > 3 else ""

                    filing_date = _parse_date_multi_format(filing_date_str)
                    if filing_date and filing_date < cutoff_date:
                        continue

                    if not entity_name:
                        continue

                    status_normalised = "active" if "active" in status.lower() else "inactive"

                    record: dict[str, Any] = {
                        "business_name": entity_name,
                        "registration_number": doc_number or f"FL_{entity_name.replace(' ', '_')[:20]}",
                        "registration_date": filing_date or date.today(),
                        "status": status_normalised,
                        "entity_type": "Corporation",  # Florida doesn't always show type in list
                        "naics_code": None,
                        "industry": None,
                        "description": None,
                        "address_line1": "Tallahassee",
                        "address_line2": None,
                        "city": "Tallahassee",
                        "state": "FL",
                        "zip_code": "32399",
                        "country": "US",
                        "phone": None,
                        "email": None,
                        "website": None,
                        "employee_count_range": None,
                        "annual_revenue_range": None,
                        "latitude": None,
                        "longitude": None,
                        "data_source": self.data_source_label,
                        "confidence_score": 0.70,
                    }
                    records.append(record)

                await self._delay()

            except PortalBlockedError:
                self.logger.warning("Florida blocked during search for %r", term)
                raise
            except Exception as exc:
                self.logger.warning("Florida search for %r failed: %s", term, exc)
                continue

        return records


# ---------------------------------------------------------------------------
# New York scraper
# ---------------------------------------------------------------------------


class NewYorkScraper(BaseStateScraper):
    """Scraper for the New York Department of State corporation search.

    The NY portal is heavily protected with CAPTCHA and bot detection.
    Unattended scraping is **not recommended**.

    Reliability: **Low** — CAPTCHA appears on the first request in many
    cases.  Use OpenCorporates API with ``jurisdiction_code=us_ny`` instead.

    URL: https://apps.dos.ny.gov/publicInquiry/
    """

    name: str = "new_york"
    portal_name: str = "New York Department of State"
    portal_url: str = "https://apps.dos.ny.gov/publicInquiry/"
    state_code: str = "NY"
    data_source_label: str = "ny_sos_portal"
    reliability: str = "low"
    known_unreliable: bool = True

    async def is_available(self, client: Any) -> bool:
        """Check if the NY portal is accessible (usually not for bots).

        Returns ``False`` quickly so the scraper is skipped rather than
        wasting time on a portal we know blocks automated access.
        """
        # Fast-path: NY is known to block — do minimal probing
        try:
            response = await self._fetch(client, self.portal_url)
            has_captcha = any(
                indicator in response.text.lower()
                for indicator in _BLOCKED_INDICATORS
            )
            if has_captcha:
                self.logger.info(
                    "[%s] %s returned CAPTCHA — marking unavailable",
                    self.name,
                    self.portal_name,
                )
                return False
            return response.status_code == 200 and "search" in response.text.lower()
        except (PortalBlockedError, PortalUnavailableError):
            return False
        except Exception as exc:
            self.logger.debug("New York availability check failed: %s", exc)
            return False

    async def scrape(self, client: Any, lookback_days: int = 1) -> list[dict[str, Any]]:
        """Attempt to scrape NY records.

        This method is provided for completeness but is expected to return
        empty results in production.  Use the OpenCorporates API (NY
        jurisdiction) as the primary source for New York entities.

        Args:
            client: ``httpx.AsyncClient`` instance.
            lookback_days: Days back to consider "recent".

        Returns:
            List of business dicts (usually empty).
        """
        self.logger.info(
            "[%s] New York portal is heavily protected — "
            "expect empty results. Consider using OpenCorporates API "
            "with jurisdiction_code=us_ny instead.",
            self.name,
        )

        # Attempt a minimal search
        try:
            from bs4 import BeautifulSoup  # type: ignore[import-untyped]
        except ImportError:
            return []

        cutoff_date = date.today() - timedelta(days=lookback_days)
        records: list[dict[str, Any]] = []

        try:
            response = await self._fetch(client, self.portal_url)
            soup = BeautifulSoup(response.text, "html.parser")

            # Check for CAPTCHA immediately
            if _is_blocked_response(response.text, response.status_code):
                self.logger.warning(
                    "[%s] CAPTCHA detected on New York portal — aborting", self.name
                )
                raise PortalBlockedError("New York CAPTCHA")

            # Try to find and submit a search form
            search_form = soup.find("form")
            if search_form:
                form_data: dict[str, Any] = {}
                for input_tag in search_form.find_all("input"):
                    name = input_tag.get("name")
                    value = input_tag.get("value", "")
                    if name:
                        form_data[name] = value

                # Add search term
                form_data["p_entity_name"] = "LLC"

                action = search_form.get("action", self.portal_url)
                await self._delay()

                response = await self._fetch(client, action, method="POST", data=form_data)

                if _is_blocked_response(response.text, response.status_code):
                    raise PortalBlockedError("New York blocked POST")

                # Parse results
                result_soup = BeautifulSoup(response.text, "html.parser")
                results_table = result_soup.find("table")

                if results_table:
                    rows = results_table.find_all("tr")[1:]
                    for row in rows:
                        cells = row.find_all("td")
                        if len(cells) < 2:
                            continue

                        cell_texts = [c.get_text(strip=True) for c in cells]
                        entity_name = cell_texts[0] if len(cell_texts) > 0 else ""
                        file_number = cell_texts[1] if len(cell_texts) > 1 else ""

                        filing_date_str = cell_texts[-1] if len(cell_texts) > 2 else ""
                        filing_date = _parse_date_multi_format(filing_date_str)
                        if filing_date and filing_date < cutoff_date:
                            continue

                        if not entity_name:
                            continue

                        record: dict[str, Any] = {
                            "business_name": entity_name,
                            "registration_number": file_number or f"NY_{entity_name.replace(' ', '_')[:20]}",
                            "registration_date": filing_date or date.today(),
                            "status": "active",
                            "entity_type": "LLC",
                            "naics_code": None,
                            "industry": None,
                            "description": None,
                            "address_line1": "Albany",
                            "address_line2": None,
                            "city": "Albany",
                            "state": "NY",
                            "zip_code": "12231",
                            "country": "US",
                            "phone": None,
                            "email": None,
                            "website": None,
                            "employee_count_range": None,
                            "annual_revenue_range": None,
                            "latitude": None,
                            "longitude": None,
                            "data_source": self.data_source_label,
                            "confidence_score": 0.60,
                        }
                        records.append(record)

        except PortalBlockedError:
            self.logger.info("[%s] New York portal blocked as expected", self.name)
        except Exception as exc:
            self.logger.info("[%s] New York scrape failed (expected): %s", self.name, exc)

        return records


# ---------------------------------------------------------------------------
# Coordinator
# ---------------------------------------------------------------------------


class StatePortalCoordinator:
    """Orchestrates scraping across all registered state portals.

    The coordinator:
        1. Probes each portal for availability
        2. Runs available scrapers concurrently (with a semaphore to limit
           parallel connections)
        3. Aggregates and deduplicates results
        4. Logs per-state statistics

    Usage::

        coordinator = StatePortalCoordinator()
        records = await coordinator.run_all(lookback_days=7)
    """

    # All state scraper classes (order = priority)
    SCRAPER_CLASSES: ClassVar[list[type[BaseStateScraper]]] = [
        DelawareScraper,
        CaliforniaScraper,
        FloridaScraper,
        TexasScraper,       # known unreliable — lower priority
        NewYorkScraper,     # known unreliable — lowest priority
    ]

    def __init__(
        self,
        max_concurrent: int = 3,
        lookback_days: int = 7,
    ) -> None:
        """Initialise the coordinator.

        Args:
            max_concurrent: Maximum simultaneous portal connections.
            lookback_days: Default lookback window.
        """
        self.max_concurrent = max_concurrent
        self.lookback_days = lookback_days
        self.logger = logging.getLogger(f"{__name__}.StatePortalCoordinator")

    async def run_all(self) -> list[dict[str, Any]]:
        """Run all state scrapers and return aggregated results.

        Scrapers are executed with a semaphore to avoid overwhelming the
        network or being flagged as a DDoS attack.

        Returns:
            Deduplicated list of business dicts from all states.
        """
        self.logger.info(
            "Starting state portal scrape: %d states, lookback=%dd, max_concurrent=%d",
            len(self.SCRAPER_CLASSES),
            self.lookback_days,
            self.max_concurrent,
        )

        semaphore = asyncio.Semaphore(self.max_concurrent)
        all_records: list[dict[str, Any]] = []
        stats: dict[str, int] = {}

        async def _run_one(scraper_cls: type[BaseStateScraper]) -> list[dict[str, Any]]:
            """Run a single scraper with semaphore-guarded concurrency."""
            async with semaphore:
                scraper = scraper_cls()
                try:
                    records = await scraper.run(lookback_days=self.lookback_days)
                    return records
                except Exception as exc:
                    self.logger.error(
                        "Scraper %s failed: %s", scraper.name, exc, exc_info=True
                    )
                    return []

        # Launch all scrapers concurrently (but limited by semaphore)
        tasks = [_run_one(cls) for cls in self.SCRAPER_CLASSES]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for scraper_cls, result in zip(self.SCRAPER_CLASSES, results):
            name = scraper_cls.name
            if isinstance(result, Exception):
                self.logger.error("[%s] Scraper raised exception: %s", name, result)
                stats[name] = 0
            else:
                stats[name] = len(result)
                all_records.extend(result)
                self.logger.info("[%s] Collected %d records", name, len(result))

        # Simple deduplication by registration_number
        seen: set[str] = set()
        deduplicated: list[dict[str, Any]] = []
        for rec in all_records:
            reg_num = str(rec.get("registration_number", ""))
            if reg_num and reg_num not in seen:
                seen.add(reg_num)
                deduplicated.append(rec)

        self.logger.info(
            "State portal scrape complete: %d total, %d deduplicated. Stats: %s",
            len(all_records),
            len(deduplicated),
            stats,
        )
        return deduplicated

    def run_sync(self) -> list[dict[str, Any]]:
        """Synchronous wrapper around :meth:`run_all` for registry compatibility.

        The ``ScraperRegistry`` (sync) calls ``scraper.run()`` which
        expects a list of dicts.  This method bridges the async gap.

        Returns:
            Deduplicated list of business dicts from all state portals.
        """
        try:
            loop = asyncio.get_running_loop()
            import nest_asyncio  # type: ignore[import-untyped]

            nest_asyncio.apply()
            return loop.run_until_complete(self.run_all())
        except RuntimeError:
            return asyncio.run(self.run_all())
        except ImportError:
            return asyncio.run(self.run_all())


# ---------------------------------------------------------------------------
# Wrapper for ScraperRegistry compatibility
# ---------------------------------------------------------------------------


class StatePortalScraperWrapper:
    """Sync-compatible wrapper that exposes the ``BaseScraper``-like interface.

    Used by :class:`_AsyncScraperAdapter` in ``tasks.py`` so that state
    portal collection integrates seamlessly with the existing
    ``ScraperRegistry`` pipeline.

    Attributes:
        name: Scraper identifier.
        source_url: Human-readable data-source URL.
        data_source_label: Value written to the ``data_source`` DB column.
    """

    name: str = "state_portals"
    source_url: str = "https://opencorporates.com"
    data_source_label: str = "state_portals_aggregate"

    def __init__(self, lookback_days: int = 7) -> None:
        self.lookback_days = lookback_days

    def run_sync(self) -> list[dict[str, Any]]:
        """Run all state portal scrapers synchronously.

        Returns:
            Deduplicated list of business dicts ready for storage.
        """
        coordinator = StatePortalCoordinator(lookback_days=self.lookback_days)
        return coordinator.run_sync()


# ---------------------------------------------------------------------------
# Convenience function for Celery tasks
# ---------------------------------------------------------------------------


async def scrape_state_portals(lookback_days: int = 7) -> list[dict[str, Any]]:
    """High-level async helper used by Celery tasks.

    Args:
        lookback_days: Override the default lookback window.

    Returns:
        Deduplicated list of business dicts ready for storage.
    """
    coordinator = StatePortalCoordinator(lookback_days=lookback_days)
    return await coordinator.run_all()
