"""FreshLead API data pipeline package.

This package contains:
    - scrapers: Data collection from public business registries
    - enrichers: Data enrichment (geocoding, industry classification)
    - tasks: Celery background task definitions
"""

# Lazy import to avoid hard dependency on Celery at package load time
try:
    from app.pipeline.tasks import celery_app

    __all__ = ["celery_app"]
except ImportError:
    __all__ = []
