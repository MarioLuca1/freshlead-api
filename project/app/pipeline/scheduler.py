"""Celery Beat schedule configuration for the FreshLead API data pipeline.

Defines the periodic task schedule that orchestrates:
    1. Daily data collection from OpenCorporates API (02:00 UTC)
    2. Daily data collection from US state portals (03:00 UTC)
    3. Daily enrichment of newly scraped records (05:00 UTC)
    4. Weekly cleanup of old pipeline logs (Sunday 06:00 UTC)

The schedule is applied directly to the existing ``celery_app`` instance
from :mod:`app.pipeline.tasks`.

Usage:
    Start the Celery Beat scheduler with::

        celery -A app.pipeline.scheduler beat --loglevel=info

    Or, if your project uses a single Celery app entry-point::

        celery -A app.pipeline.tasks beat --loglevel=info

Environment variables:
    PIPELINE_SCHEDULE_ENABLED — set to ``"false"`` to disable the beat
                                schedule (useful for staging environments).
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Import the Celery app from tasks module
# ---------------------------------------------------------------------------

from app.pipeline.tasks import celery_app

# ---------------------------------------------------------------------------
# Feature flag
# ---------------------------------------------------------------------------

SCHEDULE_ENABLED: bool = os.getenv("PIPELINE_SCHEDULE_ENABLED", "true").lower() in (
    "true",
    "1",
    "yes",
    "on",
)

# ---------------------------------------------------------------------------
# Celery Beat schedule definition
# ---------------------------------------------------------------------------

beat_schedule: dict[str, dict[str, Any]] = {
    # ------------------------------------------------------------------
    # Daily data collection — OpenCorporates API
    # ------------------------------------------------------------------
    "scrape-opencorporates-daily": {
        "task": "app.pipeline.scheduler.scrape_opencorporates_task",
        "schedule": "cron",  # 02:00 UTC daily
        "args": (),
        "kwargs": {
            "lookback_days": 1,
        },
        "options": {
            "queue": "pipeline",
            "priority": 5,
        },
    },
    # ------------------------------------------------------------------
    # Daily data collection — US state portals
    # ------------------------------------------------------------------
    "scrape-state-portals-daily": {
        "task": "app.pipeline.scheduler.scrape_state_portals_task",
        "schedule": "cron",  # 03:00 UTC daily
        "args": (),
        "kwargs": {
            "lookback_days": 1,
        },
        "options": {
            "queue": "pipeline",
            "priority": 5,
        },
    },
    # ------------------------------------------------------------------
    # Daily enrichment — geocode + industry classification
    # ------------------------------------------------------------------
    "enrich-new-records-daily": {
        "task": "app.pipeline.scheduler.enrich_new_records_task",
        "schedule": "cron",  # 05:00 UTC daily
        "args": (),
        "kwargs": {
            "batch_size": 200,
        },
        "options": {
            "queue": "pipeline",
            "priority": 3,
        },
    },
    # ------------------------------------------------------------------
    # Weekly maintenance — cleanup old logs
    # ------------------------------------------------------------------
    "cleanup-old-logs-weekly": {
        "task": "app.pipeline.scheduler.cleanup_old_logs_task",
        "schedule": "cron",  # Sunday 06:00 UTC
        "args": (),
        "kwargs": {
            "retention_days": 30,
        },
        "options": {
            "queue": "pipeline",
            "priority": 1,
        },
    },
}

# ---------------------------------------------------------------------------
# Apply schedule to Celery app
# ---------------------------------------------------------------------------

celery_app.conf.beat_schedule = {}

if SCHEDULE_ENABLED:
    # Import celery.schedules here to avoid issues when the file is imported
    # purely for the celery_app reference.
    from celery.schedules import crontab

    celery_app.conf.beat_schedule = {
        "scrape-opencorporates-daily": {
            "task": "app.pipeline.scheduler.scrape_opencorporates_task",
            "schedule": crontab(hour=2, minute=0),
            "kwargs": {"lookback_days": 1},
            "options": {"queue": "pipeline"},
        },
        "scrape-state-portals-daily": {
            "task": "app.pipeline.scheduler.scrape_state_portals_task",
            "schedule": crontab(hour=3, minute=0),
            "kwargs": {"lookback_days": 1},
            "options": {"queue": "pipeline"},
        },
        "enrich-new-records-daily": {
            "task": "app.pipeline.scheduler.enrich_new_records_task",
            "schedule": crontab(hour=5, minute=0),
            "kwargs": {"batch_size": 200},
            "options": {"queue": "pipeline"},
        },
        "cleanup-old-logs-weekly": {
            "task": "app.pipeline.scheduler.cleanup_old_logs_task",
            "schedule": crontab(hour=6, minute=0, day_of_week=0),  # Sunday
            "kwargs": {"retention_days": 30},
            "options": {"queue": "pipeline"},
        },
    }

    celery_app.conf.timezone = "UTC"
    celery_app.conf.enable_utc = True

    logger.info(
        "Celery Beat schedule configured with %d tasks",
        len(celery_app.conf.beat_schedule),
    )
else:
    logger.warning(
        "PIPELINE_SCHEDULE_ENABLED=false — beat schedule is empty. "
        "Tasks must be triggered manually."
    )

# ---------------------------------------------------------------------------
# Task definitions (Celery shared tasks)
# ---------------------------------------------------------------------------
# These tasks wrap the async scrapers and store results in the database.
# They are registered with the same celery_app imported above.


@celery_app.task(
    bind=True,
    name="app.pipeline.scheduler.scrape_opencorporates_task",
    max_retries=3,
    default_retry_delay=300,  # 5 minutes
    time_limit=3600,          # 1 hour
    soft_time_limit=3300,     # 55 minutes
)
def scrape_opencorporates_task(
    self,
    lookback_days: int = 1,
) -> dict[str, Any]:
    """Celery task: Scrape newly registered businesses from OpenCorporates.

    Executes the :class:`OpenCorporatesScraper` for all configured US-state
    jurisdictions and persists valid records to the database.

    Schedule:
        Daily at 02:00 UTC.

    Args:
        lookback_days: Number of days back to search (default 1).

    Returns:
        Dict with ``status``, ``records_scraped``, ``records_inserted``,
        ``api_calls_made``, ``errors``, and ``timestamp``.
    """
    import asyncio

    from app.database import AsyncSessionLocal
    from app.models.business import Business
    from app.pipeline.scrapers.opencorporates import OpenCorporatesScraper

    task_id = self.request.id
    start_time = datetime.now(timezone.utc)
    logger.info("[%s] Starting scrape_opencorporates_task (lookback=%dd)", task_id, lookback_days)

    errors: list[str] = []
    records_inserted = 0

    try:
        # Step 1: Run the scraper
        scraper = OpenCorporatesScraper(lookback_days=lookback_days)
        try:
            loop = asyncio.get_event_loop()
            records = loop.run_until_complete(scraper.run())
        except Exception as exc:
            logger.error("[%s] OpenCorporates scraper failed: %s", task_id, exc)
            errors.append(f"Scraper error: {exc}")
            raise self.retry(exc=exc)

        logger.info("[%s] Scraped %d records from OpenCorporates", task_id, len(records))

        if not records:
            return {
                "status": "success",
                "records_scraped": 0,
                "records_inserted": 0,
                "api_calls_made": scraper._api_calls_made,
                "errors": [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }

        # Step 2: Persist to database (async session)
        async def _persist_records(record_list: list[dict[str, Any]]) -> int:
            """Insert records with deduplication check."""
            inserted = 0
            async with AsyncSessionLocal() as session:
                for rec in record_list:
                    try:
                        # Deduplication: check by registration_number
                        from sqlalchemy import select
                        reg_num = rec.get("registration_number")
                        if reg_num:
                            existing = await session.execute(
                                select(Business).where(
                                    Business.registration_number == reg_num
                                )
                            )
                            if existing.scalar_one_or_none():
                                logger.debug("Skipping duplicate: %s", reg_num)
                                continue

                        business = Business(**rec)
                        session.add(business)
                        inserted += 1

                        # Commit in batches of 50
                        if inserted % 50 == 0:
                            await session.commit()
                            logger.info("[%s] Inserted %d records...", task_id, inserted)

                    except Exception as exc:
                        logger.warning("[%s] Failed to insert record: %s", task_id, exc)
                        errors.append(str(exc))
                        continue

                await session.commit()
            return inserted

        try:
            loop = asyncio.get_event_loop()
            records_inserted = loop.run_until_complete(_persist_records(records))
        except Exception as exc:
            logger.error("[%s] Database persistence failed: %s", task_id, exc)
            errors.append(f"Database error: {exc}")
            raise self.retry(exc=exc)

        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        logger.info(
            "[%s] Completed: %d scraped, %d inserted in %.1fs",
            task_id,
            len(records),
            records_inserted,
            duration,
        )

        return {
            "status": "success",
            "records_scraped": len(records),
            "records_inserted": records_inserted,
            "api_calls_made": scraper._api_calls_made,
            "errors": errors,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": duration,
        }

    except Exception as exc:
        logger.exception("[%s] Task failed: %s", task_id, exc)
        try:
            raise self.retry(exc=exc)
        except Exception:
            return {
                "status": "failed",
                "records_scraped": 0,
                "records_inserted": 0,
                "api_calls_made": 0,
                "errors": errors + [str(exc)],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }


@celery_app.task(
    bind=True,
    name="app.pipeline.scheduler.scrape_state_portals_task",
    max_retries=2,
    default_retry_delay=600,  # 10 minutes
    time_limit=7200,          # 2 hours (state portals are slow)
    soft_time_limit=6600,     # 1h 50m
)
def scrape_state_portals_task(
    self,
    lookback_days: int = 1,
) -> dict[str, Any]:
    """Celery task: Scrape recently registered businesses from state portals.

    Executes all available state scrapers (DE, CA, FL, TX, NY) concurrently
    and persists valid records to the database.

    Schedule:
        Daily at 03:00 UTC (after OpenCorporates to avoid overlapping API
        rate limits).

    Args:
        lookback_days: Number of days back to search (default 1).

    Returns:
        Dict with ``status``, ``records_scraped``, ``records_inserted``,
        ``per_state_breakdown``, ``errors``, and ``timestamp``.
    """
    import asyncio

    from app.database import AsyncSessionLocal
    from app.models.business import Business
    from app.pipeline.scrapers.state_portals import StatePortalCoordinator

    task_id = self.request.id
    start_time = datetime.now(timezone.utc)
    logger.info("[%s] Starting scrape_state_portals_task (lookback=%dd)", task_id, lookback_days)

    errors: list[str] = []
    records_inserted = 0
    per_state: dict[str, int] = {}

    try:
        # Step 1: Run the coordinator
        coordinator = StatePortalCoordinator(lookback_days=lookback_days)
        try:
            loop = asyncio.get_event_loop()
            records = loop.run_until_complete(coordinator.run_all())
        except Exception as exc:
            logger.error("[%s] State portal coordinator failed: %s", task_id, exc)
            errors.append(f"Coordinator error: {exc}")
            raise self.retry(exc=exc)

        logger.info("[%s] Scraped %d records from state portals", task_id, len(records))

        # Track per-state counts (records are stamped with data_source)
        for rec in records:
            source = rec.get("data_source", "unknown")
            per_state[source] = per_state.get(source, 0) + 1

        if not records:
            return {
                "status": "success",
                "records_scraped": 0,
                "records_inserted": 0,
                "per_state_breakdown": {},
                "errors": [],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }

        # Step 2: Persist to database
        async def _persist_records(record_list: list[dict[str, Any]]) -> int:
            """Insert records with deduplication check."""
            inserted = 0
            async with AsyncSessionLocal() as session:
                for rec in record_list:
                    try:
                        from sqlalchemy import select
                        reg_num = rec.get("registration_number")
                        if reg_num:
                            existing = await session.execute(
                                select(Business).where(
                                    Business.registration_number == reg_num
                                )
                            )
                            if existing.scalar_one_or_none():
                                continue

                        business = Business(**rec)
                        session.add(business)
                        inserted += 1

                        if inserted % 50 == 0:
                            await session.commit()
                            logger.info("[%s] Inserted %d records...", task_id, inserted)

                    except Exception as exc:
                        logger.warning("[%s] Failed to insert record: %s", task_id, exc)
                        errors.append(str(exc))
                        continue

                await session.commit()
            return inserted

        try:
            loop = asyncio.get_event_loop()
            records_inserted = loop.run_until_complete(_persist_records(records))
        except Exception as exc:
            logger.error("[%s] Database persistence failed: %s", task_id, exc)
            errors.append(f"Database error: {exc}")
            raise self.retry(exc=exc)

        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        logger.info(
            "[%s] Completed: %d scraped, %d inserted in %.1fs. By state: %s",
            task_id,
            len(records),
            records_inserted,
            duration,
            per_state,
        )

        return {
            "status": "success",
            "records_scraped": len(records),
            "records_inserted": records_inserted,
            "per_state_breakdown": per_state,
            "errors": errors,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": duration,
        }

    except Exception as exc:
        logger.exception("[%s] Task failed: %s", task_id, exc)
        try:
            raise self.retry(exc=exc)
        except Exception:
            return {
                "status": "failed",
                "records_scraped": 0,
                "records_inserted": 0,
                "per_state_breakdown": {},
                "errors": errors + [str(exc)],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }


@celery_app.task(
    bind=True,
    name="app.pipeline.scheduler.enrich_new_records_task",
    max_retries=3,
    default_retry_delay=300,
    time_limit=3600,
    soft_time_limit=3300,
)
def enrich_new_records_task(
    self,
    batch_size: int = 200,
) -> dict[str, Any]:
    """Celery task: Enrich newly scraped records with geocoding and industry data.

    Finds business records that are missing ``industry``, ``latitude``, or
    ``longitude`` and processes them in batches.

    Schedule:
        Daily at 05:00 UTC (after both scraping tasks complete).

    Args:
        batch_size: Maximum number of records to process per run.

    Returns:
        Dict with ``status``, ``processed``, ``industry_enriched``,
        ``geocoded``, ``errors``, and ``timestamp``.
    """
    import asyncio

    from app.database import AsyncSessionLocal
    from app.models.business import Business
    from sqlalchemy import select, or_

    task_id = self.request.id
    start_time = datetime.now(timezone.utc)
    logger.info("[%s] Starting enrich_new_records_task (batch_size=%d)", task_id, batch_size)

    errors: list[str] = []
    processed = 0
    industry_enriched = 0
    geocoded = 0

    try:
        async def _enrich() -> dict[str, int]:
            """Async enrichment logic."""
            nonlocal processed, industry_enriched, geocoded

            async with AsyncSessionLocal() as session:
                # Fetch unenriched records
                result = await session.execute(
                    select(Business)
                    .where(
                        or_(
                            Business.industry.is_(None),
                            Business.latitude.is_(None),
                            Business.longitude.is_(None),
                        )
                    )
                    .limit(batch_size)
                )
                businesses = result.scalars().all()

                logger.info("[%s] Found %d unenriched businesses", task_id, len(businesses))

                # Attempt to import enrichers
                try:
                    from app.pipeline.enrichers.geocoder import Geocoder
                    from app.pipeline.enrichers.industry_classifier import IndustryClassifier

                    geocoder = Geocoder()
                    classifier = IndustryClassifier()
                except ImportError as exc:
                    logger.warning("[%s] Enrichers not available: %s", task_id, exc)
                    return {"processed": 0, "industry_enriched": 0, "geocoded": 0}

                for business in businesses:
                    try:
                        changes: dict[str, Any] = {}

                        # --- Industry classification ---
                        if not business.industry:
                            try:
                                classification = classifier.classify(
                                    description=business.description or "",
                                    naics_code=business.naics_code,
                                )
                                if isinstance(classification, dict):
                                    changes["industry"] = classification.get("industry_name")
                                    changes["confidence_score"] = classification.get(
                                        "confidence_score", 0.8
                                    )
                                    if classification.get("naics_code") and not business.naics_code:
                                        changes["naics_code"] = classification["naics_code"]
                                    industry_enriched += 1
                            except Exception as exc:
                                logger.debug(
                                    "[%s] Industry classification failed for %s: %s",
                                    task_id,
                                    business.id,
                                    exc,
                                )

                        # --- Geocoding ---
                        if business.latitude is None or business.longitude is None:
                            try:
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
                            except Exception as exc:
                                logger.debug(
                                    "[%s] Geocoding failed for %s: %s",
                                    task_id,
                                    business.id,
                                    exc,
                                )

                        # Apply changes
                        if changes:
                            for key, value in changes.items():
                                if value is not None:
                                    setattr(business, key, value)
                            processed += 1

                        # Commit every 10 records
                        if processed % 10 == 0:
                            await session.commit()

                    except Exception as exc:
                        logger.warning("[%s] Error enriching %s: %s", task_id, business.id, exc)
                        errors.append(str(exc))
                        continue

                await session.commit()

            return {
                "processed": processed,
                "industry_enriched": industry_enriched,
                "geocoded": geocoded,
            }

        try:
            loop = asyncio.get_event_loop()
            stats = loop.run_until_complete(_enrich())
        except Exception as exc:
            logger.error("[%s] Enrichment failed: %s", task_id, exc)
            errors.append(f"Enrichment error: {exc}")
            raise self.retry(exc=exc)

        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        logger.info(
            "[%s] Completed: %d processed, %d industry, %d geocoded in %.1fs",
            task_id,
            stats["processed"],
            stats["industry_enriched"],
            stats["geocoded"],
            duration,
        )

        return {
            "status": "success",
            "processed": stats["processed"],
            "industry_enriched": stats["industry_enriched"],
            "geocoded": stats["geocoded"],
            "errors": errors,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": duration,
        }

    except Exception as exc:
        logger.exception("[%s] Task failed: %s", task_id, exc)
        try:
            raise self.retry(exc=exc)
        except Exception:
            return {
                "status": "failed",
                "processed": processed,
                "industry_enriched": industry_enriched,
                "geocoded": geocoded,
                "errors": errors + [str(exc)],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }


@celery_app.task(
    bind=True,
    name="app.pipeline.scheduler.cleanup_old_logs_task",
    max_retries=2,
    default_retry_delay=300,
    time_limit=1800,      # 30 minutes
    soft_time_limit=1500,  # 25 minutes
)
def cleanup_old_logs_task(
    self,
    retention_days: int = 30,
) -> dict[str, Any]:
    """Celery task: Clean up old pipeline execution logs and stale data.

    Removes task execution records and any temporary artifacts older than
    the retention period.

    Schedule:
        Weekly on Sunday at 06:00 UTC.

    Args:
        retention_days: Age in days beyond which logs are deleted.

    Returns:
        Dict with ``status``, ``records_cleaned``, ``errors``, and
        ``timestamp``.
    """
    import asyncio

    from app.database import AsyncSessionLocal
    from app.models.business import Business
    from sqlalchemy import delete, func

    task_id = self.request.id
    start_time = datetime.now(timezone.utc)
    logger.info(
        "[%s] Starting cleanup_old_logs_task (retention=%dd)",
        task_id,
        retention_days,
    )

    errors: list[str] = []
    records_cleaned = 0

    try:
        # Clean up old businesses with very low confidence scores that
        # haven't been updated recently — these are typically failed scrapes
        # or test data
        async def _cleanup() -> int:
            async with AsyncSessionLocal() as session:
                cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

                # Find old records with confidence_score < 0.5 (likely bad data)
                # that have never been updated
                from sqlalchemy import and_

                result = await session.execute(
                    delete(Business)
                    .where(
                        and_(
                            Business.confidence_score < 0.5,
                            Business.created_at < cutoff,
                            Business.updated_at == Business.created_at,  # never updated
                        )
                    )
                )
                cleaned = result.rowcount or 0
                await session.commit()
                return cleaned

        try:
            loop = asyncio.get_event_loop()
            records_cleaned = loop.run_until_complete(_cleanup())
        except Exception as exc:
            logger.error("[%s] Cleanup query failed: %s", task_id, exc)
            errors.append(f"Cleanup error: {exc}")
            raise self.retry(exc=exc)

        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        logger.info(
            "[%s] Cleanup completed: %d records removed in %.1fs",
            task_id,
            records_cleaned,
            duration,
        )

        return {
            "status": "success",
            "records_cleaned": records_cleaned,
            "retention_days": retention_days,
            "errors": errors,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": duration,
        }

    except Exception as exc:
        logger.exception("[%s] Task failed: %s", task_id, exc)
        try:
            raise self.retry(exc=exc)
        except Exception:
            return {
                "status": "failed",
                "records_cleaned": 0,
                "retention_days": retention_days,
                "errors": errors + [str(exc)],
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_seconds": (datetime.now(timezone.utc) - start_time).total_seconds(),
            }
