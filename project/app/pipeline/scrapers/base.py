"""Base scraper interface and registry for FreshLead API pipeline.

Provides:
    - BaseScraper: Abstract base class defining the scraper contract
    - ScraperRegistry: Central registry for discovering and running all scrapers
    - Built-in retry logic, rate limiting, logging, and user-agent rotation
"""

from __future__ import annotations

import logging
import random
import time
from abc import ABC, abstractmethod
from typing import Any, Optional

from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
    RetryError,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Default configuration
# ---------------------------------------------------------------------------

DEFAULT_USER_AGENTS: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14.5; rv:127.0) Gecko/20100101 Firefox/127.0",
]

DEFAULT_REQUEST_TIMEOUT: int = 30
DEFAULT_RATE_LIMIT_DELAY: tuple[float, float] = (1.0, 3.0)  # min, max seconds
DEFAULT_RETRY_ATTEMPTS: int = 3


class BaseScraper(ABC):
    """Abstract base class for all FreshLead data scrapers.

    Subclasses **must** implement:
        - :meth:`scrape` — fetch raw records from a data source
        - :meth:`parse` — transform a raw record into structured dict
        - :meth:`validate` — ensure a parsed record has required fields

    The class provides built-in utilities:
        - Retry logic via *tenacity*
        - Configurable request timeouts
        - Politeness delays between requests
        - Rotating user-agent strings
        - Structured logging
    """

    # Override in subclass
    name: str = "base"
    source_url: str = ""
    data_source_label: str = "unknown"

    def __init__(
        self,
        user_agents: Optional[list[str]] = None,
        request_timeout: int = DEFAULT_REQUEST_TIMEOUT,
        rate_limit_delay: tuple[float, float] = DEFAULT_RATE_LIMIT_DELAY,
        retry_attempts: int = DEFAULT_RETRY_ATTEMPTS,
    ) -> None:
        self.user_agents = user_agents or DEFAULT_USER_AGENTS.copy()
        self.request_timeout = request_timeout
        self.rate_limit_delay = rate_limit_delay
        self.retry_attempts = retry_attempts
        self.logger = logging.getLogger(f"{__name__}.{self.name}")

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abstractmethod
    def scrape(self) -> list[dict[str, Any]]:
        """Fetch raw business records from the data source.

        Returns:
            A list of raw dicts — one per business record.  The exact
            shape depends on the upstream source; each element is later
            passed through :meth:`parse` and :meth:`validate`.
        """

    @abstractmethod
    def parse(self, raw_data: dict[str, Any]) -> dict[str, Any]:
        """Transform a raw record into a structured dictionary.

        The returned dict should align with the ``BusinessCreate`` Pydantic
        schema fields so that downstream tasks can persist it directly.

        Args:
            raw_data: A single raw record from :meth:`scrape`.

        Returns:
            A structured dict ready for validation / insertion.
        """

    @abstractmethod
    def validate(self, data: dict[str, Any]) -> bool:
        """Check whether *data* contains the minimal required fields.

        Args:
            data: Output from :meth:`parse`.

        Returns:
            ``True`` when the record is valid enough to persist.
        """

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def get_random_user_agent(self) -> str:
        """Return a random user-agent string for request headers."""
        return random.choice(self.user_agents)

    def politeness_delay(self) -> None:
        """Sleep for a random duration between *rate_limit_delay* bounds.

        Call this between consecutive HTTP requests to avoid hammering
        the upstream source.
        """
        delay = random.uniform(*self.rate_limit_delay)
        self.logger.debug("Politeness delay: %.2f seconds", delay)
        time.sleep(delay)

    @retry(
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        stop=stop_after_attempt(DEFAULT_RETRY_ATTEMPTS),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def fetch_with_retry(self, url: str, **kwargs: Any) -> Any:
        """HTTP GET with automatic retries and polite delays.

        Thin wrapper around ``requests.get`` that injects a random
        ``User-Agent`` header, respects *request_timeout*, and retries
        on transient network errors.

        Args:
            url: Target URL.
            **kwargs: Passed through to ``requests.get``.

        Returns:
            ``requests.Response`` object on success.

        Raises:
            RetryError: When all retry attempts are exhausted.
            ImportError: If ``requests`` is not installed.
        """
        try:
            import requests
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "The 'requests' package is required for BaseScraper.fetch_with_retry. "
                "Install it with: pip install requests"
            ) from exc

        headers = kwargs.pop("headers", {})
        headers.setdefault("User-Agent", self.get_random_user_agent())

        self.logger.debug("Fetching %s (timeout=%ds)", url, self.request_timeout)

        try:
            resp = requests.get(
                url,
                headers=headers,
                timeout=self.request_timeout,
                **kwargs,
            )
            resp.raise_for_status()
            return resp
        except (requests.ConnectionError, requests.Timeout) as exc:
            self.logger.warning("Transient error fetching %s: %s", url, exc)
            raise ConnectionError(f"Failed to fetch {url}: {exc}") from exc
        except requests.HTTPError as exc:
            self.logger.error("HTTP error %s from %s", exc.response.status_code, url)
            raise

    def run(self) -> list[dict[str, Any]]:
        """Execute the full scraper lifecycle: scrape → parse → validate.

        This is the **primary entry-point** called by Celery tasks and
        the ``ScraperRegistry``.  It catches unhandled exceptions so that
        a single broken scraper does not crash the entire pipeline.

        Returns:
            A list of validated, structured dicts.  May be empty if the
            source is unreachable or yields no valid records.
        """
        self.logger.info("[%s] Starting scraper run", self.name)

        try:
            raw_records = self.scrape()
        except Exception as exc:
            self.logger.exception("[%s] scrape() failed: %s", self.name, exc)
            return []

        self.logger.info("[%s] Scraped %d raw records", self.name, len(raw_records))

        valid: list[dict[str, Any]] = []
        for idx, raw in enumerate(raw_records):
            try:
                parsed = self.parse(raw)
                if self.validate(parsed):
                    # Stamp with scraper metadata
                    parsed.setdefault("data_source", self.data_source_label)
                    valid.append(parsed)
                else:
                    self.logger.debug("[%s] Record %d failed validation", self.name, idx)
            except Exception as exc:
                self.logger.warning("[%s] Error parsing record %d: %s", self.name, idx, exc)

        self.logger.info(
            "[%s] Completed: %d valid / %d raw records",
            self.name,
            len(valid),
            len(raw_records),
        )
        return valid


class ScraperRegistry:
    """Central registry that discovers, stores, and runs scrapers.

    Usage::

        registry = ScraperRegistry()
        registry.register(MyScraper())
        all_results = registry.run_all()
    """

    def __init__(self) -> None:
        self._scrapers: dict[str, BaseScraper] = {}
        self.logger = logging.getLogger(f"{__name__}.ScraperRegistry")

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, scraper: BaseScraper) -> None:
        """Add a scraper instance to the registry.

        Args:
            scraper: Configured ``BaseScraper`` subclass instance.

        Raises:
            ValueError: If a scraper with the same name is already registered.
        """
        if scraper.name in self._scrapers:
            raise ValueError(f"Scraper '{scraper.name}' is already registered")
        self._scrapers[scraper.name] = scraper
        self.logger.info("Registered scraper: %s", scraper.name)

    def unregister(self, name: str) -> None:
        """Remove a scraper by name."""
        self._scrapers.pop(name, None)
        self.logger.info("Unregistered scraper: %s", name)

    def get(self, name: str) -> Optional[BaseScraper]:
        """Retrieve a scraper by name."""
        return self._scrapers.get(name)

    def list_scrapers(self) -> list[str]:
        """Return names of all registered scrapers."""
        return list(self._scrapers.keys())

    @property
    def count(self) -> int:
        """Number of registered scrapers."""
        return len(self._scrapers)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def run_all(self, fail_fast: bool = False) -> dict[str, list[dict[str, Any]]]:
        """Execute **every** registered scraper and collect results.

        Args:
            fail_fast: If ``True``, the first scraper exception propagates
                       and halts execution.  Default ``False`` means each
                       scraper is isolated — one failure does not affect
                       the others.

        Returns:
            Mapping of scraper name → list of validated records.
        """
        results: dict[str, list[dict[str, Any]]] = {}
        self.logger.info("Running %d scraper(s)", self.count)

        for name, scraper in self._scrapers.items():
            try:
                records = scraper.run()
                results[name] = records
            except Exception as exc:
                self.logger.error("Scraper '%s' failed: %s", name, exc)
                results[name] = []
                if fail_fast:
                    raise

        total = sum(len(v) for v in results.values())
        self.logger.info("All scrapers finished. Total records: %d", total)
        return results

    def run_one(self, name: str) -> list[dict[str, Any]]:
        """Run a single scraper by name.

        Args:
            name: Registered scraper name.

        Returns:
            List of validated records from that scraper.

        Raises:
            KeyError: If the scraper is not registered.
        """
        scraper = self._scrapers[name]
        return scraper.run()
