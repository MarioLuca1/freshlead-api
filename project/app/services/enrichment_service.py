"""Data enrichment service for FreshLead API.

Stubs for industry classification and geocoding.
These can be expanded with actual ML models or API integrations.
"""


class EnrichmentService:
    """Service for enriching business data with additional attributes."""

    # Simple keyword-to-NAICS mapping for demo purposes
    _NAICS_MAPPING = {
        "restaurant": "722511",
        "software": "511210",
        "consulting": "541611",
        "construction": "236220",
        "retail": "454110",
        "healthcare": "621111",
        "finance": "523110",
        "real estate": "531210",
        "manufacturing": "339999",
        "education": "611420",
        "transportation": "484110",
        "marketing": "541810",
        "law": "541110",
        "accounting": "541211",
        "engineering": "541330",
        "technology": "541512",
    }

    @staticmethod
    def classify_industry(business_name: str, description: str | None = None) -> dict:
        """Classify a business into an industry and NAICS code.

        Uses simple keyword matching. In production, this would use
        a trained ML model or external API.

        Args:
            business_name: The business name.
            description: Optional business description.

        Returns:
            Dictionary with industry and naics_code.
        """
        text = f"{business_name} {description or ''}".lower()

        for keyword, naics in EnrichmentService._NAICS_MAPPING.items():
            if keyword in text:
                industry = keyword.title()
                if keyword == "technology":
                    industry = "Technology Services"
                elif keyword == "real estate":
                    industry = "Real Estate"
                elif keyword == "healthcare":
                    industry = "Healthcare"
                return {
                    "industry": industry,
                    "naics_code": naics,
                }

        return {
            "industry": "General Services",
            "naics_code": "999999",
        }

    @staticmethod
    def geocode_address(
        address: str,
        city: str,
        state: str,
        zip_code: str,
    ) -> dict:
        """Geocode an address to latitude/longitude.

        Stub implementation — in production, this would call
        a geocoding API like Google Maps, Mapbox, or Nominatim.

        Args:
            address: Street address.
            city: City name.
            state: State code.
            zip_code: ZIP code.

        Returns:
            Dictionary with latitude and longitude (or None).
        """
        # Return None to indicate geocoding not performed
        # In production, integrate with a real geocoding service
        return {
            "latitude": None,
            "longitude": None,
        }
