"""Sample data generator for FreshLead API pipeline.

Provides :class:`SampleDataGenerator` which creates realistic synthetic
business records for demo / development purposes.  It also serves as a
reference implementation of :class:`BaseScraper`.
"""

from __future__ import annotations

import logging
import random
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from app.pipeline.scrapers.base import BaseScraper
from app.schemas.business import BusinessCreate

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Synthetic data vocabularies
# ---------------------------------------------------------------------------

_ENTITY_SUFFIXES: list[str] = ["LLC", "Inc.", "Corp.", "Corporation", "Ltd.", "Partnership", "PLLC"]

_ENTITY_TYPES: list[str] = ["LLC", "Corporation", "Partnership", "Sole Proprietorship"]

_COMPANY_PREFIXES: list[str] = [
    "Summit", "Apex", "BrightWave", "Quantum", "Pinnacle", "Evergreen",
    "Horizon", "Sterling", "Nova", "Atlas", "Crest", "Vantage",
    "Zenith", "Pioneer", "Omni", "Fusion", "Nexus", "Echo",
    "Stellar", "Prime", "Keystone", "BlueRidge", "Golden", "Pacific",
    "Northern", "Southland", "Metro", "ClearView", "Data", "Core",
    "Swift", "Dynamic", "United", "Premier", "Elite", "Select",
    "Grand", "Royal", "Alliance", "Synergy", "Integra", "NextGen",
    "True", "Smart", "Rapid", "Direct", "Global", "American",
]

_COMPANY_MIDDLES: list[str] = [
    "Logistics", "Technologies", "Solutions", "Services", "Group",
    "Holdings", "Ventures", "Capital", "Partners", "Consulting",
    "Management", "Systems", "Networks", "Digital", "Innovations",
    "Enterprises", "Industries", "Resources", "Properties", "Media",
    "Marketing", "Designs", "Health", "Energy", "Builders",
    "Construction", "Foods", "Transport", "Shipping", "Retail",
    "Financial", "Legal", "Medical", "Auto", "Realty",
    "Software", "Cloud", "Security", "Analytics", "Communications",
]

_EMPLOYEE_RANGES: list[str] = [
    "1-5", "5-10", "10-25", "25-50", "50-100", "100-250",
    "250-500", "500-1000", "1000-5000", "5000+",
]

_REVENUE_RANGES: list[str] = [
    "< $100K", "$100K - $500K", "$500K - $1M", "$1M - $5M",
    "$5M - $10M", "$10M - $50M", "$50M - $100M", "$100M+",
]

# Full list of US states (abbrev → name)
_US_STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}

# Major US cities per state for realistic address generation
_STATE_CITIES: dict[str, list[str]] = {
    "AL": ["Birmingham", "Montgomery", "Huntsville", "Mobile"],
    "AK": ["Anchorage", "Fairbanks", "Juneau", "Wasilla"],
    "AZ": ["Phoenix", "Tucson", "Mesa", "Scottsdale", "Tempe", "Chandler"],
    "AR": ["Little Rock", "Fayetteville", "Fort Smith", "Springdale"],
    "CA": ["Los Angeles", "San Francisco", "San Diego", "Sacramento", "San Jose", "Oakland", "Fresno", "Irvine"],
    "CO": ["Denver", "Colorado Springs", "Aurora", "Boulder", "Fort Collins"],
    "CT": ["Hartford", "New Haven", "Stamford", "Bridgeport"],
    "DE": ["Wilmington", "Dover", "Newark", "Rehoboth Beach"],
    "FL": ["Miami", "Orlando", "Tampa", "Jacksonville", "Fort Lauderdale", "Naples", "Tallahassee"],
    "GA": ["Atlanta", "Savannah", "Augusta", "Macon", "Athens"],
    "HI": ["Honolulu", "Hilo", "Kailua", "Kahului"],
    "ID": ["Boise", "Idaho Falls", "Nampa", "Twin Falls"],
    "IL": ["Chicago", "Springfield", "Naperville", "Peoria", "Rockford"],
    "IN": ["Indianapolis", "Fort Wayne", "Bloomington", "South Bend"],
    "IA": ["Des Moines", "Cedar Rapids", "Davenport", "Iowa City"],
    "KS": ["Wichita", "Overland Park", "Kansas City", "Topeka"],
    "KY": ["Louisville", "Lexington", "Bowling Green", "Frankfort"],
    "LA": ["New Orleans", "Baton Rouge", "Shreveport", "Lafayette"],
    "ME": ["Portland", "Bangor", "Augusta", "Lewiston"],
    "MD": ["Baltimore", "Annapolis", "Frederick", "Bethesda"],
    "MA": ["Boston", "Cambridge", "Worcester", "Springfield"],
    "MI": ["Detroit", "Grand Rapids", "Ann Arbor", "Lansing"],
    "MN": ["Minneapolis", "Saint Paul", "Rochester", "Duluth"],
    "MS": ["Jackson", "Gulfport", "Biloxi", "Hattiesburg"],
    "MO": ["Kansas City", "St. Louis", "Springfield", "Columbia"],
    "MT": ["Billings", "Missoula", "Great Falls", "Bozeman"],
    "NE": ["Omaha", "Lincoln", "Bellevue", "Grand Island"],
    "NV": ["Las Vegas", "Reno", "Henderson", "Carson City"],
    "NH": ["Manchester", "Nashua", "Concord", "Portsmouth"],
    "NJ": ["Newark", "Jersey City", "Trenton", "Princeton", "Atlantic City"],
    "NM": ["Albuquerque", "Santa Fe", "Las Cruces", "Taos"],
    "NY": ["New York", "Buffalo", "Rochester", "Albany", "Syracuse", "Ithaca"],
    "NC": ["Charlotte", "Raleigh", "Greensboro", "Asheville", "Durham"],
    "ND": ["Fargo", "Bismarck", "Grand Forks", "Minot"],
    "OH": ["Columbus", "Cleveland", "Cincinnati", "Dayton", "Toledo"],
    "OK": ["Oklahoma City", "Tulsa", "Norman", "Stillwater"],
    "OR": ["Portland", "Eugene", "Salem", "Bend"],
    "PA": ["Philadelphia", "Pittsburgh", "Harrisburg", "Allentown", "State College"],
    "RI": ["Providence", "Newport", "Warwick", "Cranston"],
    "SC": ["Charleston", "Columbia", "Greenville", "Myrtle Beach"],
    "SD": ["Sioux Falls", "Rapid City", "Aberdeen", "Pierre"],
    "TN": ["Nashville", "Memphis", "Knoxville", "Chattanooga"],
    "TX": ["Houston", "Dallas", "Austin", "San Antonio", "Fort Worth", "El Paso", "Lubbock"],
    "UT": ["Salt Lake City", "Provo", "Ogden", "Park City"],
    "VT": ["Burlington", "Montpelier", "Rutland", "Brattleboro"],
    "VA": ["Virginia Beach", "Richmond", "Norfolk", "Charlottesville", "Roanoke"],
    "WA": ["Seattle", "Spokane", "Tacoma", "Bellevue", "Olympia"],
    "WV": ["Charleston", "Huntington", "Morgantown", "Wheeling"],
    "WI": ["Milwaukee", "Madison", "Green Bay", "Kenosha"],
    "WY": ["Cheyenne", "Casper", "Laramie", "Jackson"],
    "DC": ["Washington"],
}

# NAICS code → industry mapping (common 2-digit sectors)
_NAICS_SECTORS: dict[str, str] = {
    "11": "Agriculture, Forestry, Fishing and Hunting",
    "21": "Mining, Quarrying, and Oil and Gas Extraction",
    "22": "Utilities",
    "23": "Construction",
    "31": "Manufacturing",
    "32": "Manufacturing",
    "33": "Manufacturing",
    "42": "Wholesale Trade",
    "44": "Retail Trade",
    "45": "Retail Trade",
    "48": "Transportation and Warehousing",
    "49": "Transportation and Warehousing",
    "51": "Information",
    "52": "Finance and Insurance",
    "53": "Real Estate and Rental and Leasing",
    "54": "Professional, Scientific, and Technical Services",
    "55": "Management of Companies and Enterprises",
    "56": "Administrative and Support Services",
    "61": "Educational Services",
    "62": "Health Care and Social Assistance",
    "71": "Arts, Entertainment, and Recreation",
    "72": "Accommodation and Food Services",
    "81": "Other Services (except Public Administration)",
    "92": "Public Administration",
}

# Detailed sub-industry mappings
_NAICS_DETAIL: dict[str, dict[str, str]] = {
    "11": {"1111": "Oilseed and Grain Farming", "1121": "Cattle Ranching", "1131": "Timber Tract Operations"},
    "21": {"2111": "Oil and Gas Extraction", "2121": "Coal Mining", "2131": "Support Activities for Mining"},
    "22": {"2211": "Electric Power Generation", "2212": "Natural Gas Distribution", "2213": "Water Supply"},
    "23": {"2361": "Residential Building Construction", "2371": "Utility System Construction", "2381": "Foundation Contractors"},
    "31": {"3111": "Animal Food Manufacturing", "3113": "Sugar and Confectionery", "3121": "Beverage Manufacturing"},
    "42": {"4231": "Motor Vehicle Supplies", "4234": "Professional Equipment", "4236": "Electrical Goods"},
    "44": {"4411": "Automobile Dealers", "4421": "Furniture Stores", "4431": "Electronics Stores"},
    "48": {"4811": "Scheduled Air Transportation", "4821": "Rail Transportation", "4841": "General Freight Trucking"},
    "51": {"5112": "Software Publishers", "5171": "Wired Telecommunications", "5182": "Data Processing Services"},
    "52": {"5221": "Depository Credit Intermediation", "5231": "Securities and Commodity Contracts", "5241": "Insurance Carriers"},
    "53": {"5311": "Lessors of Real Estate", "5312": "Offices of Real Estate Agents", "5321": "Automotive Equipment Rental"},
    "54": {"5411": "Legal Services", "5413": "Architectural Services", "5415": "Computer Systems Design", "5416": "Management Consulting"},
    "56": {"5611": "Office Administrative Services", "5614": "Business Support Services", "5617": "Services to Buildings"},
    "62": {"6211": "Offices of Physicians", "6212": "Offices of Dentists", "6221": "General Medical Hospitals"},
    "71": {"7111": "Performing Arts Companies", "7121": "Museums and Historical Sites", "7139": "Other Amusement Industries"},
    "72": {"7211": "Traveler Accommodation", "7221": "Full-Service Restaurants", "7223": "Special Food Services"},
    "81": {"8111": "Automotive Repair", "8121": "Personal Care Services", "8131": "Religious Organizations"},
}

_STREET_SUFFIXES: list[str] = [
    "St", "Ave", "Blvd", "Dr", "Ln", "Rd", "Way", "Pl", "Ct", "Ter",
    "Pkwy", "Cir", "Hwy", "Trl", "Loop",
]

_ADDRESS_STREET_NAMES: list[str] = [
    "Main", "Oak", "Pine", "Maple", "Cedar", "Elm", "Washington", "Lake",
    "Hill", "Park", "Ridge", "Meadow", "Spring", "Valley", "Broad",
    "Market", "Commerce", "Union", "Central", "Riverside", "Highland",
    "Jefferson", "Madison", "Monroe", "Adams", "Lincoln", "Grant",
    "Franklin", "Hamilton", "Jackson", "Clayton", "Peachtree",
]


def _random_registration_number() -> str:
    """Generate a realistic state registration number."""
    return f"{random.randint(2024, 2026)}{random.randint(10000000, 99999999)}"


def _random_naics() -> tuple[str, str, str]:
    """Return (naics_code, industry_name, sub_industry)."""
    sector_key = random.choice(list(_NAICS_SECTORS.keys()))
    industry = _NAICS_SECTORS[sector_key]

    sub_industry = "General"
    naics_code = f"{sector_key}----"[:6]

    detail = _NAICS_DETAIL.get(sector_key, {})
    if detail:
        detail_key = random.choice(list(detail.keys()))
        sub_industry = detail[detail_key]
        naics_code = detail_key.ljust(6, "0")
    else:
        naics_code = f"{sector_key}{random.randint(1000, 9999)}"

    return naics_code, industry, sub_industry


class SampleDataGenerator(BaseScraper):
    """Generate realistic synthetic business records for demo / development.

    This class implements the :class:`BaseScraper` interface and produces
    up to 1,000 realistic ``BusinessCreate``-compatible records using
    combinatorial company name generation, real US geography, and valid
    NAICS codes.

    It is used both as:
        - A **demo data source** when real scrapers have no data yet.
        - A **reference implementation** for building production scrapers.

    Example::

        gen = SampleDataGenerator()
        records = gen.generate_batch(500)   # list[BusinessCreate]
    """

    name: str = "sample_generator"
    source_url: str = "internal://synthetic"
    data_source_label: str = "synthetic_demo"

    def __init__(
        self,
        user_agents: list[str] | None = None,
        request_timeout: int = 30,
        rate_limit_delay: tuple[float, float] = (0.01, 0.05),
        retry_attempts: int = 3,
        seed: int | None = None,
    ) -> None:
        super().__init__(user_agents, request_timeout, rate_limit_delay, retry_attempts)
        self._faker = None  # lazily imported
        self._seed = seed

    # ------------------------------------------------------------------
    # Faker helpers
    # ------------------------------------------------------------------

    def _get_faker(self) -> Any:
        """Lazily import and configure Faker."""
        if self._faker is None:
            try:
                from faker import Faker
            except ImportError as exc:  # pragma: no cover
                raise ImportError(
                    "The 'faker' package is required for SampleDataGenerator. "
                    "Install it with: pip install faker"
                ) from exc
            self._faker = Faker("en_US")
            if self._seed is not None:
                Faker.seed(self._seed)
                random.seed(self._seed)
        return self._faker

    # ------------------------------------------------------------------
    # Generators
    # ------------------------------------------------------------------

    def _random_state_and_city(self) -> tuple[str, str]:
        """Pick a random US state and one of its major cities."""
        state = random.choice(list(_US_STATES.keys()))
        city = random.choice(_STATE_CITIES[state])
        return state, city

    def _random_company_name(self) -> str:
        """Generate a realistic company name."""
        prefix = random.choice(_COMPANY_PREFIXES)
        middle = random.choice(_COMPANY_MIDDLES)

        patterns = [
            f"{prefix} {middle} {random.choice(_ENTITY_SUFFIXES)}",
            f"{prefix} {middle}",
            f"{prefix} & {random.choice(_COMPANY_PREFIXES)} {middle} {random.choice(_ENTITY_SUFFIXES)}",
            f"{prefix} {middle} Group",
            f"{prefix} {middle} {random.choice(_COMPANY_PREFIXES)} {random.choice(_ENTITY_SUFFIXES)}",
        ]
        return random.choice(patterns)

    def _random_address(self, city: str, state: str) -> dict[str, str]:
        """Generate a realistic street address."""
        faker = self._get_faker()
        street_num = random.randint(100, 9999)
        street_name = random.choice(_ADDRESS_STREET_NAMES)
        suffix = random.choice(_STREET_SUFFIXES)
        address = f"{street_num} {street_name} {suffix}"

        # Occasionally add an apartment / suite number
        if random.random() < 0.25:
            address += f", Suite {random.randint(100, 999)}"

        zip_code = faker.zipcode_in_state(state_abbr=state) if hasattr(faker, "zipcode_in_state") else f"{random.randint(10000, 99999)}"

        return {
            "address_line1": address,
            "city": city,
            "state": state,
            "zip_code": zip_code,
        }

    def _random_contact_info(self) -> dict[str, str | None]:
        """Generate optional contact fields."""
        faker = self._get_faker()
        info: dict[str, str | None] = {
            "phone": None,
            "email": None,
            "website": None,
        }

        if random.random() < 0.80:
            info["phone"] = faker.phone_number()
        if random.random() < 0.60:
            info["email"] = faker.company_email()
        if random.random() < 0.50:
            domain = faker.domain_name()
            info["website"] = f"https://www.{domain}"

        return info

    def _random_description(self, industry: str, sub_industry: str) -> str:
        """Generate a plausible business description."""
        templates = [
            f"A leading provider of {sub_industry.lower()} solutions in the {industry.lower()} sector.",
            f"Specializes in {sub_industry.lower()} serving clients across the {industry.lower()} industry.",
            f"Full-service {sub_industry.lower()} company focused on the {industry.lower()} market.",
            f"Premier {sub_industry.lower()} firm offering comprehensive solutions for {industry.lower()}.",
            f"Innovative {sub_industry.lower()} business delivering value to the {industry.lower()} community.",
        ]
        return random.choice(templates)

    # ------------------------------------------------------------------
    # BaseScraper interface
    # ------------------------------------------------------------------

    def scrape(self) -> list[dict[str, Any]]:
        """Return 1000 raw synthetic records.

        For this generator, "scraping" is simply synthesising data in-memory.
        """
        self.logger.info("[%s] Generating 1000 synthetic business records", self.name)
        raw: list[dict[str, Any]] = []
        for _ in range(1000):
            raw.append({"_synthetic": True})
        return raw

    def parse(self, raw_data: dict[str, Any]) -> dict[str, Any]:
        """Build a structured business record from scratch."""
        state, city = self._random_state_and_city()
        address = self._random_address(city, state)
        contacts = self._random_contact_info()
        naics_code, industry, sub_industry = _random_naics()
        entity_type = random.choice(_ENTITY_TYPES)

        # Registration date within last 90 days
        days_back = random.randint(0, 90)
        reg_date = date.today() - timedelta(days=days_back)

        company_name = self._random_company_name()

        record: dict[str, Any] = {
            "business_name": company_name,
            "registration_number": _random_registration_number(),
            "registration_date": reg_date,
            "status": "active",
            "entity_type": entity_type,
            "naics_code": naics_code,
            "industry": industry,
            "description": self._random_description(industry, sub_industry),
            "address_line1": address["address_line1"],
            "address_line2": None,
            "city": address["city"],
            "state": state,
            "zip_code": address["zip_code"],
            "country": "US",
            "phone": contacts["phone"],
            "email": contacts["email"],
            "website": contacts["website"],
            "employee_count_range": random.choice(_EMPLOYEE_RANGES),
            "annual_revenue_range": random.choice(_REVENUE_RANGES),
            "latitude": None,
            "longitude": None,
            "data_source": self.data_source_label,
            "confidence_score": round(random.uniform(0.70, 0.99), 2),
        }
        return record

    def validate(self, data: dict[str, Any]) -> bool:
        """Check that all required BusinessCreate fields are present."""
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
        return all(data.get(field) for field in required)

    # ------------------------------------------------------------------
    # Batch generation (public API)
    # ------------------------------------------------------------------

    def generate_batch(self, count: int = 1000) -> list[BusinessCreate]:
        """Create *count* validated ``BusinessCreate`` Pydantic instances.

        This is the primary method used by the Celery task and demo setup.

        Args:
            count: Number of records to generate (default 1000).

        Returns:
            A list of validated :class:`BusinessCreate` models ready for
            database insertion.
        """
        self.logger.info("[%s] Generating batch of %d business records", self.name, count)

        results: list[BusinessCreate] = []
        for i in range(count):
            raw = {"_batch_index": i}
            try:
                parsed = self.parse(raw)
                if not self.validate(parsed):
                    self.logger.debug("Record %d failed validation, skipping", i)
                    continue

                # Convert date object to string for Pydantic compatibility if needed
                if isinstance(parsed.get("registration_date"), date):
                    pass  # Pydantic v2 handles date objects directly

                business = BusinessCreate(**parsed)
                results.append(business)
            except Exception as exc:
                self.logger.warning("Error creating record %d: %s", i, exc)

        self.logger.info(
            "[%s] Batch complete: %d/%d records generated successfully",
            self.name,
            len(results),
            count,
        )
        return results
