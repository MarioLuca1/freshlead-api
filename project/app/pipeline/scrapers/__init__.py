"""Scrapers package for FreshLead API pipeline.

Provides data collection interfaces and implementations for business registration data.
"""

from app.pipeline.scrapers.base import BaseScraper, ScraperRegistry
from app.pipeline.scrapers.sample_generator import SampleDataGenerator

__all__ = ["BaseScraper", "ScraperRegistry", "SampleDataGenerator"]
