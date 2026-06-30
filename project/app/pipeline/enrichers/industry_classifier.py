"""Industry classification module for FreshLead API pipeline.

Maps business descriptions and NAICS codes to standardized industry
categories with confidence scoring and sub-industry granularity.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# NAICS lookup tables
# ---------------------------------------------------------------------------

# 2-digit NAICS sectors → high-level industry names
_NAICS_SECTOR_MAP: dict[str, str] = {
    "11": "Agriculture",
    "21": "Mining",
    "22": "Utilities",
    "23": "Construction",
    "31": "Manufacturing",
    "32": "Manufacturing",
    "33": "Manufacturing",
    "42": "Wholesale Trade",
    "44": "Retail Trade",
    "45": "Retail Trade",
    "48": "Transportation",
    "49": "Transportation",
    "51": "Information",
    "52": "Finance",
    "53": "Real Estate",
    "54": "Professional Services",
    "55": "Management",
    "56": "Administrative Support",
    "61": "Educational Services",
    "62": "Healthcare",
    "71": "Arts/Entertainment",
    "72": "Accommodation/Food",
    "81": "Other Services",
    "92": "Public Administration",
}

# 4-6 digit NAICS → sub-industry names
_NAICS_DETAIL_MAP: dict[str, str] = {
    # Agriculture
    "1111": "Oilseed and Grain Farming",
    "1112": "Vegetable and Melon Farming",
    "1113": "Fruit and Tree Nut Farming",
    "1114": "Greenhouse and Nursery",
    "1121": "Cattle Ranching",
    "1122": "Hog and Pig Farming",
    "1123": "Poultry and Egg Production",
    "1131": "Timber Tract Operations",
    "1132": "Forest Nurseries",
    # Mining
    "2111": "Oil and Gas Extraction",
    "2121": "Coal Mining",
    "2122": "Metal Ore Mining",
    "2123": "Nonmetallic Mineral Mining",
    # Utilities
    "2211": "Electric Power Generation",
    "2212": "Natural Gas Distribution",
    "2213": "Water and Sewage",
    # Construction
    "2361": "Residential Building",
    "2362": "Nonresidential Building",
    "2371": "Utility System Construction",
    "2372": "Land Subdivision",
    "2373": "Highway and Street",
    "2381": "Foundation Contractors",
    "2382": "Building Equipment Contractors",
    "2383": "Building Finishing Contractors",
    # Manufacturing
    "3111": "Animal Food Manufacturing",
    "3113": "Sugar and Confectionery",
    "3115": "Dairy Product Manufacturing",
    "3121": "Beverage Manufacturing",
    "3161": "Leather and Footwear",
    "3211": "Sawmills and Wood Products",
    "3221": "Pulp and Paper Mills",
    "3241": "Petroleum Refining",
    "3251": "Basic Chemicals",
    "3254": "Pharmaceuticals",
    "3261": "Plastics Products",
    "3311": "Iron and Steel Mills",
    "3321": "Forging and Stamping",
    "3331": "Agricultural Machinery",
    "3336": "Engines and Turbines",
    "3341": "Computer Equipment",
    "3344": "Semiconductors",
    "3345": "Navigation and Instruments",
    "3351": "Electric Lighting",
    "3361": "Motor Vehicle Manufacturing",
    "3364": "Aerospace Parts",
    "3371": "Household Furniture",
    "3391": "Medical Equipment",
    # Wholesale Trade
    "4231": "Motor Vehicle Supplies",
    "4232": "Furniture Wholesale",
    "4233": "Lumber Wholesale",
    "4234": "Professional Equipment",
    "4236": "Electrical Goods",
    "4237": "Hardware Wholesale",
    # Retail Trade
    "4411": "Automobile Dealers",
    "4413": "Auto Parts Stores",
    "4421": "Furniture Stores",
    "4431": "Electronics Stores",
    "4441": "Building Material Stores",
    "4451": "Grocery Stores",
    "4452": "Specialty Food Stores",
    "4461": "Health and Personal Care",
    "4471": "Gasoline Stations",
    "4481": "Clothing Stores",
    "4511": "Sporting Goods Stores",
    "4512": "Book and Music Stores",
    "4521": "Department Stores",
    "4531": "Florists",
    "4532": "Office Supplies",
    "4541": "Electronic Shopping",
    # Transportation
    "4811": "Scheduled Air Transportation",
    "4821": "Rail Transportation",
    "4831": "Deep Sea Shipping",
    "4841": "General Freight Trucking",
    "4842": "Specialized Freight",
    "4851": "Urban Transit Systems",
    "4853": "Taxi and Limousine",
    "4861": "Pipeline Transportation",
    "4871": "Scenic and Sightseeing",
    "4881": "Airport Operations",
    "4882": "Support Activities for Rail",
    "4884": "Support Activities for Road",
    "4885": "Freight Transportation Arrangement",
    # Information
    "5111": "Newspaper and Book Publishing",
    "5112": "Software Publishers",
    "5121": "Motion Picture and Video",
    "5122": "Sound Recording",
    "5151": "Radio and Television",
    "5171": "Wired Telecommunications",
    "5172": "Wireless Telecommunications",
    "5174": "Satellite Telecommunications",
    "5182": "Data Processing and Hosting",
    "5191": "Other Information Services",
    # Finance
    "5221": "Depository Credit Intermediation",
    "5222": "Nondepository Credit",
    "5223": "Activities Related to Credit",
    "5231": "Securities and Commodity Contracts",
    "5232": "Securities Brokers",
    "5241": "Insurance Carriers",
    "5242": "Insurance Agencies",
    "5251": "Pension Funds",
    "5259": "Other Investment Pools",
    # Real Estate
    "5311": "Lessors of Real Estate",
    "5312": "Offices of Real Estate Agents",
    "5313": "Activities Related to Real Estate",
    "5321": "Automotive Equipment Rental",
    "5322": "Consumer Goods Rental",
    "5323": "General Rental Centers",
    "5331": "Lessors of Nonfinancial Intangible",
    # Professional Services
    "5411": "Legal Services",
    "5412": "Accounting and Bookkeeping",
    "5413": "Architectural Services",
    "5414": "Specialized Design",
    "5415": "Computer Systems Design",
    "5416": "Management Consulting",
    "5417": "Scientific Research",
    "5418": "Advertising and PR",
    "5419": "Other Professional Services",
    # Management
    "5511": "Management of Companies",
    # Administrative Support
    "5611": "Office Administrative Services",
    "5612": "Facilities Support",
    "5613": "Employment Services",
    "5614": "Business Support Services",
    "5615": "Travel Arrangement",
    "5616": "Investigation and Security",
    "5617": "Services to Buildings",
    # Educational Services
    "6111": "Elementary and Secondary Schools",
    "6112": "Junior Colleges",
    "6113": "Colleges and Universities",
    "6114": "Business and Computer Training",
    "6115": "Technical and Trade Schools",
    "6116": "Other Schools and Instruction",
    # Healthcare
    "6211": "Offices of Physicians",
    "6212": "Offices of Dentists",
    "6213": "Offices of Other Practitioners",
    "6214": "Outpatient Care Centers",
    "6215": "Medical and Diagnostic Labs",
    "6216": "Home Health Care",
    "6219": "Other Ambulatory Care",
    "6221": "General Medical Hospitals",
    "6222": "Psychiatric Hospitals",
    "6231": "Nursing Care Facilities",
    "6232": "Residential Care Facilities",
    "6241": "Individual and Family Services",
    "6242": "Community Food Services",
    "6243": "Vocational Rehabilitation",
    "6244": "Child Day Care Services",
    # Arts/Entertainment
    "7111": "Performing Arts Companies",
    "7112": "Spectator Sports",
    "7113": "Promoters of Events",
    "7114": "Agents for Artists",
    "7115": "Independent Artists",
    "7121": "Museums and Historical Sites",
    "7131": "Amusement Parks and Arcades",
    "7132": "Gambling Industries",
    "7139": "Other Amusement Industries",
    # Accommodation/Food
    "7211": "Traveler Accommodation",
    "7212": "RV Parks and Recreational Camps",
    "7213": "Rooming and Boarding Houses",
    "7221": "Full-Service Restaurants",
    "7222": "Limited-Service Restaurants",
    "7223": "Special Food Services",
    "7224": "Drinking Places",
    # Other Services
    "8111": "Automotive Repair",
    "8112": "Electronic Repair",
    "8113": "Commercial Machinery Repair",
    "8114": "Household Goods Repair",
    "8121": "Personal Care Services",
    "8122": "Death Care Services",
    "8123": "Drycleaning and Laundry",
    "8129": "Other Personal Services",
    "8131": "Religious Organizations",
    "8132": "Grantmaking Foundations",
    "8133": "Social Advocacy Organizations",
    "8134": "Civic and Social Organizations",
    "8139": "Business and Professional Associations",
    # Public Administration
    "9211": "Executive and Legislative",
    "9221": "Justice and Public Order",
    "9231": "Administration of Human Resources",
    "9241": "Administration of Environmental Programs",
    "9251": "Administration of Housing Programs",
    "9261": "Administration of Economic Programs",
    "9271": "Space Research and Technology",
    "9281": "National Security and International",
}

# Keyword → (industry_name, naics_prefix) mappings for fallback classification
_KEYWORD_MAP: list[tuple[list[str], str, str]] = [
    # (keywords, industry_name, naics_prefix)
    (["farm", "agriculture", "crop", "livestock", "ranch", "dairy", "vineyard"], "Agriculture", "11"),
    (["mine", "mining", "quarry", "oil", "gas", "drilling", "petroleum", "coal"], "Mining", "21"),
    (["utility", "electric", "water", "sewage", "natural gas", "power plant"], "Utilities", "22"),
    (["construction", "builder", "contractor", "renovation", "remodeling", "carpentry", "plumbing", "electrical contractor", "roofing", "masonry"], "Construction", "23"),
    (["manufacturing", "factory", "fabrication", "assembly", "production", "mfg", "machining", "processing plant"], "Manufacturing", "31"),
    (["wholesale", "distributor", "distribution", "supply", "wholesaler"], "Wholesale Trade", "42"),
    (["retail", "store", "shop", "boutique", "outlet", "dealer", "market", "mart"], "Retail Trade", "44"),
    (["trucking", "transport", "logistics", "shipping", "freight", "warehouse", "courier", "delivery", "carrier"], "Transportation", "48"),
    (["software", "technology", "IT services", "data processing", "telecom", "media", "publishing", "internet", "web design", "cybersecurity"], "Information", "51"),
    (["bank", "credit union", "insurance", "investment", "financial", "mortgage", "loan", "wealth management", "brokerage"], "Finance", "52"),
    (["real estate", "property management", "realtor", "leasing", "rental", "apartment", "broker"], "Real Estate", "53"),
    (["legal", "law firm", "attorney", "accounting", "consulting", "engineering", "architecture", "marketing", "advertising", "research", "design", "PR"], "Professional Services", "54"),
    (["management", "holding company", "corporate office"], "Management", "55"),
    (["staffing", "janitorial", "security", "call center", " temp agency", "employment", "facility management", "waste management"], "Administrative Support", "56"),
    (["school", "college", "university", "training", "education", "tutoring", "academy"], "Educational Services", "61"),
    (["medical", "healthcare", "clinic", "hospital", "dental", "physician", "nursing", "pharmacy", "therapy", "wellness", "home health", "veterinary"], "Healthcare", "62"),
    (["arts", "entertainment", "recreation", "sports", "fitness", "gym", "museum", "theater", "music", "gaming"], "Arts/Entertainment", "71"),
    (["restaurant", "cafe", "hotel", "motel", "lodging", "catering", "food service", "bar", "bakery"], "Accommodation/Food", "72"),
    (["salon", "barber", "repair", "laundry", "cleaning", "pet care", "photography", "parking", "funeral"], "Other Services", "81"),
    (["government", "military", "public safety", "administration", "city of", "county of", "state of"], "Public Administration", "92"),
]

# All 20 high-level industry categories
_INDUSTRY_CATEGORIES: list[str] = [
    "Agriculture",
    "Mining",
    "Utilities",
    "Construction",
    "Manufacturing",
    "Wholesale Trade",
    "Retail Trade",
    "Transportation",
    "Information",
    "Finance",
    "Real Estate",
    "Professional Services",
    "Management",
    "Administrative Support",
    "Educational Services",
    "Healthcare",
    "Arts/Entertainment",
    "Accommodation/Food",
    "Other Services",
    "Public Administration",
]


def _normalize(text: str) -> str:
    """Lowercase and strip punctuation for matching."""
    return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()


def _extract_sector(naics_code: str) -> Optional[str]:
    """Extract the 2-digit NAICS sector prefix."""
    digits = re.sub(r"\D", "", naics_code)
    if len(digits) >= 2:
        return digits[:2]
    return None


class IndustryClassifier:
    """Classify businesses into standardized industry categories.

    Uses a three-tier strategy:
        1. **Exact NAICS lookup** — if a NAICS code is provided, map it
           directly to a high-level industry and sub-industry.
        2. **Keyword fallback** — if no NAICS code matches, scan the
           business description for known industry keywords.
        3. **Default** — return ``Other Services`` with zero confidence.

    The classifier supports all 20 high-level NAICS sectors plus
    100+ granular sub-industries.

    Example::

        clf = IndustryClassifier()
        result = clf.classify(
            description="Software development and cloud hosting",
            naics_code="541511",
        )
        # {
        #   'industry_name': 'Professional Services',
        #   'naics_code': '541511',
        #   'confidence_score': 0.95,
        #   'sub_industry': 'Computer Systems Design',
        # }
    """

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def classify(
        self,
        description: str = "",
        naics_code: Optional[str] = None,
    ) -> dict[str, str | float]:
        """Classify a business by description and/or NAICS code.

        Args:
            description: Free-text business description.
            naics_code: Optional NAICS code (2-6 digits).

        Returns:
            A dict with keys:
                - ``industry_name`` (str): High-level industry category
                - ``naics_code`` (str): Best-matching NAICS code
                - ``confidence_score`` (float): 0.0–1.0
                - ``sub_industry`` (str): Granular sub-industry name
        """
        # Strategy 1: Exact NAICS lookup
        if naics_code:
            result = self._classify_by_naics(naics_code, description)
            if result["confidence_score"] >= 0.75:
                return result

        # Strategy 2: Keyword-based fallback from description
        keyword_result = self._classify_by_keywords(description)

        # If NAICS gave a lower-confidence result, blend with keyword
        if naics_code and keyword_result["confidence_score"] > 0:
            naics_result = self._classify_by_naics(naics_code, description)
            # Prefer NAICS if it matches keyword result
            if naics_result["industry_name"] == keyword_result["industry_name"]:
                return naics_result
            # Otherwise use keyword result with boosted confidence
            return keyword_result

        if keyword_result["confidence_score"] > 0:
            return keyword_result

        # Strategy 3: Default
        return self._default_result(naics_code)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _classify_by_naics(
        self,
        naics_code: str,
        description: str = "",
    ) -> dict[str, str | float]:
        """Attempt classification via NAICS code lookup."""
        digits = re.sub(r"\D", "", naics_code)
        if len(digits) < 2:
            return self._default_result(None)

        # 2-digit sector
        sector = digits[:2]
        industry = _NAICS_SECTOR_MAP.get(sector, "Other Services")

        # 4-digit detail
        detail_code = digits[:4] if len(digits) >= 4 else None
        sub_industry = _NAICS_DETAIL_MAP.get(detail_code, "General")

        # 6-digit specificity bonus
        confidence = 0.75
        if len(digits) >= 6:
            confidence = 0.95
        elif len(digits) >= 4:
            confidence = 0.85

        # Validate digits are valid NAICS
        if sector not in _NAICS_SECTOR_MAP:
            confidence *= 0.5  # Penalize unknown sector

        result: dict[str, str | float] = {
            "industry_name": industry,
            "naics_code": digits[:6],
            "confidence_score": round(confidence, 2),
            "sub_industry": sub_industry,
        }
        return result

    def _classify_by_keywords(self, description: str) -> dict[str, str | float]:
        """Attempt classification via keyword matching in description."""
        if not description:
            return self._default_result(None)

        normalized = _normalize(description)
        if not normalized:
            return self._default_result(None)

        best_score = 0.0
        best_industry = ""
        best_prefix = ""

        for keywords, industry, naics_prefix in _KEYWORD_MAP:
            score = self._score_description(normalized, keywords)
            if score > best_score:
                best_score = score
                best_industry = industry
                best_prefix = naics_prefix

        if best_score > 0:
            # Pick a representative 4-digit code
            detail_codes = [
                code for code, _ in _NAICS_DETAIL_MAP.items()
                if code.startswith(best_prefix)
            ]
            detail_code = detail_codes[0] if detail_codes else best_prefix + "00"
            sub_industry = _NAICS_DETAIL_MAP.get(detail_code, "General")

            confidence = min(0.70, best_score * 0.9)

            return {
                "industry_name": best_industry,
                "naics_code": detail_code,
                "confidence_score": round(confidence, 2),
                "sub_industry": sub_industry,
            }

        return self._default_result(None)

    @staticmethod
    def _score_description(normalized: str, keywords: list[str]) -> float:
        """Score how well *keywords* match *normalized* description.

        Returns a float 0.0–1.0 where:
            - 1.0 = exact phrase match
            - Higher = more keyword hits
        """
        if not normalized:
            return 0.0

        matches = 0
        for kw in keywords:
            kw_norm = _normalize(kw)
            if kw_norm in normalized:
                matches += 1

        if matches == 0:
            return 0.0

        # Score based on fraction of keywords matched, capped at 1.0
        score = matches / max(len(keywords) * 0.5, 1.0)
        return min(score, 1.0)

    @staticmethod
    def _default_result(naics_code: Optional[str]) -> dict[str, str | float]:
        """Return a low-confidence default classification."""
        return {
            "industry_name": "Other Services",
            "naics_code": naics_code or "",
            "confidence_score": 0.10,
            "sub_industry": "General",
        }

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @property
    def categories(self) -> list[str]:
        """Return the list of supported high-level industry categories."""
        return _INDUSTRY_CATEGORIES.copy()

    def get_sub_industries(self, industry_name: str) -> list[str]:
        """Return sub-industries for a given high-level industry."""
        prefix = None
        for sector, name in _NAICS_SECTOR_MAP.items():
            if name == industry_name:
                prefix = sector
                break

        if prefix is None:
            return []

        return [
            sub for code, sub in _NAICS_DETAIL_MAP.items()
            if code.startswith(prefix)
        ]
