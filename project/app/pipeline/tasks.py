"""Celery task definitions for the FreshLead API data pipeline.

Provides background tasks for:
    - Scraping business data from all registered sources
    - Generating sample/demo data
    - Enriching business records (geocoding + industry classification)
    - Orchestrating the daily pipeline (scrape + enrich in sequence)

Configuration:
    - ``REDIS_URL`` — Celery broker and result backend (default:
      ``redis://localhost:6379/0``)
    - ``PIPELINE_DEDUP_FIELD`` — field used for deduplication (default:
      ``registration_number``)
"""

from __future__ import annotations

import logging
import os
from typing import Any

from celery import Celery, shared_task
from celery.exceptions import MaxRetriesExceededError, SoftTimeLimitExceeded
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.pipeline.scrapers.base import BaseScraper

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Celery application configuration
# ---------------------------------------------------------------------------

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# For unit-testing / local dev without Redis, tasks degrade gracefully
# when CELERY_ALWAYS_EAGER is set.
celery_app = Celery(
    "freshlead_pipeline",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["app.pipeline.tasks"],
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # Task execution
    task_track_started=True,
    task_time_limit=3600,        # 1 hour hard limit
    task_soft_time_limit=3300,   # 55 min soft limit
    worker_prefetch_multiplier=1,
    # Results
    result_expires=86400,        # 24 hours
    # Routing
    task_default_queue="pipeline",
    # Rate limiting (tasks per second per worker)
    task_default_rate_limit="10/s",
)

# ---------------------------------------------------------------------------
# Shared retry configuration
# ---------------------------------------------------------------------------

DEFAULT_RETRY_KWARGS: dict[str, Any] = {
    "max_retries": 3,
    "countdown": 60,           # First retry in 60s
    "retry_backoff": True,
    "retry_backoff_max": 600,  # Max 10 min backoff
    "retry_jitter": True,
}


# ---------------------------------------------------------------------------
# Helper functions (outside tasks for testability)
# ---------------------------------------------------------------------------

class _AsyncScraperAdapter(BaseScraper):
    """Adapter that bridges async scrapers into the sync ScraperRegistry.

    The existing ``ScraperRegistry`` and ``BaseScraper`` infrastructure
    expects synchronous ``scrape()`` / ``parse()`` / ``validate()`` methods.
    Modern scrapers are async (httpx, aiohttp) for better concurrency.
    This adapter wraps an async-capable scraper object and runs its
    ``run_sync()`` method inside ``BaseScraper.run()``, bypassing the
    individual abstract methods.

    Args:
        async_scraper: An object with ``name``, ``data_source_label``,
            and ``run_sync()`` attributes/methods.
    """

    def __init__(self, async_scraper: Any) -> None:
        # Copy metadata from the wrapped scraper
        self._wrapped = async_scraper
        self.name = getattr(async_scraper, "name", "async_adapter")
        self.source_url = getattr(async_scraper, "source_url", "")
        self.data_source_label = getattr(
            async_scraper, "data_source_label", "async_source"
        )
        super().__init__()
        self.logger = logging.getLogger(f"{__name__}._AsyncScraperAdapter.{self.name}")

    def scrape(self) -> list[dict[str, Any]]:
        """Not used — the adapter calls ``run_sync()`` instead."""
        return []

    def parse(self, raw_data: dict[str, Any]) -> dict[str, Any]:
        """Not used — the adapter calls ``run_sync()`` instead."""
        return raw_data

    def validate(self, data: dict[str, Any]) -> bool:
        """Not used — the adapter calls ``run_sync()`` instead."""
        return True

    def run(self) -> list[dict[str, Any]]:
        """Execute the wrapped async scraper synchronously.

        Delegates to the wrapped scraper's ``run_sync()`` method which
        handles the full lifecycle internally (fetch → parse → validate).
        """
        self.logger.info("[%s] Running async scraper via adapter", self.name)
        try:
            records = self._wrapped.run_sync()
            self.logger.info(
                "[%s] Adapter completed: %d records", self.name, len(records)
            )
            return records
        except Exception as exc:
            self.logger.exception("[%s] Async scraper failed: %s", self.name, exc)
            return []


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def _deduplicate_records(
    records: list[dict[str, Any]],
    field: str = "registration_number",
) -> list[dict[str, Any]]:
    """Remove duplicate records by *field*, keeping the first occurrence.

    Args:
        records: List of business dicts.
        field: Key to use for deduplication.

    Returns:
        Deduplicated list.
    """
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []

    for rec in records:
        key = str(rec.get(field, ""))
        if key and key not in seen:
            seen.add(key)
            unique.append(rec)
        elif not key:
            # No dedup key — keep it but log a warning
            unique.append(rec)

    removed = len(records) - len(unique)
    if removed:
        logger.info("Deduplication removed %d duplicate records", removed)
    return unique


def _store_businesses(
    records: list[dict[str, Any]],
    db_session: Any = None,
) -> int:
    """Persist validated business records to the database.

    Args:
        records: List of dicts matching ``BusinessCreate`` schema.
        db_session: Optional existing DB session.

    Returns:
        Number of records successfully inserted.
    """
    from sqlalchemy.orm import Session

    from app.database import SessionLocal
    from app.models.business import Business
    from app.schemas.business import BusinessCreate

    session: Session = db_session or SessionLocal()
    inserted = 0

    try:
        for rec in records:
            try:
                # Validate through Pydantic schema
                business_create = BusinessCreate(**rec)

                # Check for existing record by registration_number
                exists = session.query(Business).filter_by(
                    registration_number=business_create.registration_number
                ).first()
                if exists:
                    logger.debug(
                        "Skipping duplicate registration: %s",
                        business_create.registration_number,
                    )
                    continue

                # Create ORM instance from validated schema
                db_business = Business(
                    business_name=business_create.business_name,
                    registration_number=business_create.registration_number,
                    registration_date=business_create.registration_date,
                    status=business_create.status,
                    entity_type=business_create.entity_type,
                    naics_code=business_create.naics_code,
                    industry=business_create.industry,
                    description=business_create.description,
                    address_line1=business_create.address_line1,
                    address_line2=business_create.address_line2,
                    city=business_create.city,
                    state=business_create.state,
                    zip_code=business_create.zip_code,
                    country=business_create.country,
                    phone=business_create.phone,
                    email=business_create.email,
                    website=business_create.website,
                    employee_count_range=business_create.employee_count_range,
                    annual_revenue_range=business_create.annual_revenue_range,
                    latitude=business_create.latitude,
                    longitude=business_create.longitude,
                    data_source=business_create.data_source,
                    confidence_score=business_create.confidence_score,
                )
                session.add(db_business)
                inserted += 1

                # Commit in batches of 100
                if inserted % 100 == 0:
                    session.commit()
                    logger.info("Inserted %d records...", inserted)

            except Exception as exc:
                logger.warning("Failed to insert record: %s", exc)
                continue

        session.commit()
        logger.info("Total records inserted: %d", inserted)

    except Exception as exc:
        session.rollback()
        logger.exception("Batch insert failed: %s", exc)
        raise
    finally:
        if db_session is None:
            session.close()

    return inserted


def _get_unenriched_businesses(
    session: Any,
    batch_size: int,
) -> list[Any]:
    """Fetch businesses that need enrichment (missing industry or lat/lng).

    Args:
        session: SQLAlchemy session.
        batch_size: Maximum records to fetch.

    Returns:
        List of Business ORM objects.
    """
    from app.models.business import Business

    return (
        session.query(Business)
        .filter(
            (Business.industry.is_(None))
            | (Business.latitude.is_(None))
            | (Business.longitude.is_(None))
        )
        .limit(batch_size)
        .all()
    )


# ---------------------------------------------------------------------------
# Celery tasks
# ---------------------------------------------------------------------------

@shared_task(
    bind=True,
    name="pipeline.scrape_all_sources",
    **DEFAULT_RETRY_KWARGS,
)
def scrape_all_sources(self) -> dict[str, Any]:
    """Run all registered scrapers, deduplicate, and store results.

    This is the main entry-point for data collection.  It:
        1. Discovers all scrapers via :class:`ScraperRegistry`
        2. Runs each scraper (isolated — one failure doesn't crash others)
        3. Deduplicates records by ``registration_number``
        4. Persists valid records to the database

    Returns:
        Dict with ``total_scraped``, ``deduplicated``, ``inserted``, and
        per-scraper breakdown.
    """
    logger.info("Task %s: Starting scrape_all_sources", self.request.id)

    try:
        from app.pipeline.scrapers.base import ScraperRegistry
        from app.pipeline.scrapers.sample_generator import SampleDataGenerator

        # Build registry and register all scrapers
        registry = ScraperRegistry()

        # Register the sample generator (always available)
        registry.register(SampleDataGenerator())

        # Register production scrapers
        from app.pipeline.scrapers.opencorporates import OpenCorporatesScraper
        from app.pipeline.scrapers.state_portals import StatePortalScraperWrapper

        # OpenCorporates API scraper (primary data source)
        oc_scraper = OpenCorporatesScraper()
        registry.register(_AsyncScraperAdapter(oc_scraper))

        # State portal scrapers (supplementary data source)
        state_scraper = StatePortalScraperWrapper()
        registry.register(_AsyncScraperAdapter(state_scraper))

        logger.info("Running %d scraper(s)", registry.count)

        # Execute all scrapers
        all_results = registry.run_all(fail_fast=False)

        # Flatten and deduplicate
        all_records: list[dict[str, Any]] = []
        per_scraper: dict[str, int] = {}

        for scraper_name, records in all_results.items():
            per_scraper[scraper_name] = len(records)
            all_records.extend(records)

        total_scraped = len(all_records)
        deduplicated = _deduplicate_records(all_records)

        logger.info(
            "Scraped %d total, %d after deduplication",
            total_scraped,
            len(deduplicated),
        )

        # Persist to database
        inserted = _store_businesses(deduplicated)

        result = {
            "total_scraped": total_scraped,
            "deduplicated": len(deduplicated),
            "inserted": inserted,
            "per_scraper": per_scraper,
        }
        logger.info("Task %s completed: %s", self.request.id, result)
        return result

    except SoftTimeLimitExceeded:
        logger.error("Task %s hit soft time limit", self.request.id)
        raise
    except Exception as exc:
        logger.exception("Task %s failed: %s", self.request.id, exc)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("Task %s exceeded max retries", self.request.id)
            raise


@shared_task(
    bind=True,
    name="pipeline.run_sample_data_generation",
    **DEFAULT_RETRY_KWARGS,
)
def run_sample_data_generation(self, count: int = 1000) -> dict[str, Any]:
    """Generate and store synthetic sample business data.

    Args:
        count: Number of records to generate (default 1000).

    Returns:
        Dict with ``requested``, ``generated``, and ``inserted`` counts.
    """
    logger.info("Task %s: Generating %d sample records", self.request.id, count)

    try:
        from app.pipeline.scrapers.sample_generator import SampleDataGenerator

        generator = SampleDataGenerator()
        records = generator.generate_batch(count)

        # Convert Pydantic models to dicts for storage
        dict_records = [r.model_dump() for r in records]

        inserted = _store_businesses(dict_records)

        result = {
            "requested": count,
            "generated": len(records),
            "inserted": inserted,
        }
        logger.info("Task %s completed: %s", self.request.id, result)
        return result

    except Exception as exc:
        logger.exception("Task %s failed: %s", self.request.id, exc)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("Task %s exceeded max retries", self.request.id)
            raise


@shared_task(
    bind=True,
    name="pipeline.enrich_businesses",
    **DEFAULT_RETRY_KWARGS,
)
def enrich_businesses(self, batch_size: int = 100) -> dict[str, Any]:
    """Process unenriched business records with geocoding and industry classification.

    For each business missing ``industry`` or ``latitude/longitude``:
        1. Classify industry from description + NAICS code
        2. Geocode the address to lat/lng
        3. Update the database record

    Args:
        batch_size: Maximum number of records to process per run.

    Returns:
        Dict with ``processed``, ``industry_enriched``, ``geocoded`` counts.
    """
    logger.info(
        "Task %s: Enriching up to %d business records", self.request.id, batch_size
    )

    from app.database import SessionLocal
    from app.models.business import Business
    from app.pipeline.enrichers.geocoder import Geocoder
    from app.pipeline.enrichers.industry_classifier import IndustryClassifier

    session = SessionLocal()
    geocoder = Geocoder()
    classifier = IndustryClassifier()

    processed = 0
    industry_enriched = 0
    geocoded = 0

    try:
        businesses = _get_unenriched_businesses(session, batch_size)
        logger.info("Found %d unenriched businesses", len(businesses))

        for business in businesses:
            try:
                changes: dict[str, Any] = {}

                # --- Industry classification ---
                if not business.industry:
                    result = classifier.classify(
                        description=business.description or "",
                        naics_code=business.naics_code,
                    )
                    changes["industry"] = result["industry_name"]
                    changes["confidence_score"] = result["confidence_score"]
                    # Update NAICS if we got a better one
                    if result["naics_code"] and not business.naics_code:
                        changes["naics_code"] = result["naics_code"]
                    industry_enriched += 1
                    logger.debug(
                        "Classified %s as %s (confidence=%.2f)",
                        business.business_name,
                        result["industry_name"],
                        result["confidence_score"],
                    )

                # --- Geocoding ---
                if business.latitude is None or business.longitude is None:
                    address = {
                        "address_line1": business.address_line1,
                        "city": business.city,
                        "state": business.state,
                        "zip_code": business.zip_code,
                    }
                    lat, lng = geocoder.geocode(address)
                    if lat is not None and lng is not None:
                        changes["latitude"] = lat
                        changes["longitude"] = lng
                        geocoded += 1
                        logger.debug(
                            "Geocoded %s, %s → (%.4f, %.4f)",
                            business.city,
                            business.state,
                            lat,
                            lng,
                        )

                # Apply changes
                if changes:
                    for key, value in changes.items():
                        setattr(business, key, value)
                    processed += 1

                # Commit every 10 records
                if processed % 10 == 0:
                    session.commit()

            except Exception as exc:
                logger.warning(
                    "Error enriching business %s: %s", business.id, exc
                )
                continue

        session.commit()

        result = {
            "processed": processed,
            "industry_enriched": industry_enriched,
            "geocoded": geocoded,
        }
        logger.info("Task %s completed: %s", self.request.id, result)
        return result

    except Exception as exc:
        session.rollback()
        logger.exception("Task %s failed: %s", self.request.id, exc)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("Task %s exceeded max retries", self.request.id)
            raise
    finally:
        session.close()


@shared_task(
    bind=True,
    name="pipeline.daily_pipeline",
    **DEFAULT_RETRY_KWARGS,
)
def daily_pipeline(self) -> dict[str, Any]:
    """Orchestrate the full daily data pipeline.

    Runs in sequence:
        1. ``scrape_all_sources`` — collect new business data
        2. ``enrich_businesses`` — classify and geocode new records

    This task is designed to be invoked by Celery Beat on a schedule
    (e.g., once per day at 02:00 UTC).

    Returns:
        Dict with ``scrape_result`` and ``enrich_result``.
    """
    logger.info("Task %s: Starting daily pipeline", self.request.id)

    try:
        # Step 1: Scrape
        logger.info("Step 1/2: Scraping all sources...")
        scrape_result = scrape_all_sources.delay()
        scrape_value = scrape_result.get(timeout=3600)

        # Step 2: Enrich
        logger.info("Step 2/2: Enriching new records...")
        enrich_result = enrich_businesses.delay(batch_size=500)
        enrich_value = enrich_result.get(timeout=1800)

        result = {
            "status": "success",
            "scrape_result": scrape_value,
            "enrich_result": enrich_value,
        }
        logger.info("Daily pipeline completed successfully: %s", result)
        return result

    except Exception as exc:
        logger.exception("Daily pipeline failed: %s", exc)
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            logger.error("Daily pipeline exceeded max retries")
            raise


@shared_task(
    name="pipeline.health_check",
)
def health_check() -> dict[str, str]:
    """Simple health check task for monitoring Celery workers.

    Returns:
        Dict confirming the worker is alive.
    """
    return {"status": "ok", "service": "freshlead-pipeline"}
