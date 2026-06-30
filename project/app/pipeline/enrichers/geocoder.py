"""Geocoding module for FreshLead API pipeline.

Provides :class:`Geocoder` which converts US address dictionaries into
(latitude, longitude) tuples.  For the demo / MVP phase, this uses a
hardcoded lookup table of 50+ major US cities with accurate coordinates.

Production path: swap the internal lookup for a call to Google Maps,
Mapbox, or Census Geocoding API.
"""

from __future__ import annotations

import logging
from typing import Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hardcoded city-center coordinates for 50+ US cities
# Coordinates sourced from US Census / Wikipedia (WGS-84)
# ---------------------------------------------------------------------------

_CITY_COORDINATES: dict[tuple[str, str], tuple[float, float]] = {
    # Alabama
    ("Birmingham", "AL"): (33.5207, -86.8025),
    ("Montgomery", "AL"): (32.3668, -86.3000),
    ("Huntsville", "AL"): (34.7304, -86.5861),
    ("Mobile", "AL"): (30.6954, -88.0399),
    # Alaska
    ("Anchorage", "AK"): (61.2181, -149.9003),
    ("Fairbanks", "AK"): (64.8378, -147.7164),
    # Arizona
    ("Phoenix", "AZ"): (33.4484, -112.0740),
    ("Tucson", "AZ"): (32.2226, -110.9747),
    ("Mesa", "AZ"): (33.4223, -111.8226),
    ("Scottsdale", "AZ"): (33.4942, -111.9261),
    ("Tempe", "AZ"): (33.4255, -111.9400),
    ("Chandler", "AZ"): (33.3062, -111.8413),
    # Arkansas
    ("Little Rock", "AR"): (34.7465, -92.2896),
    ("Fayetteville", "AR"): (36.0626, -94.1574),
    # California
    ("Los Angeles", "CA"): (34.0522, -118.2437),
    ("San Francisco", "CA"): (37.7749, -122.4194),
    ("San Diego", "CA"): (32.7157, -117.1611),
    ("Sacramento", "CA"): (38.5816, -121.4944),
    ("San Jose", "CA"): (37.3382, -121.8863),
    ("Oakland", "CA"): (37.8044, -122.2711),
    ("Fresno", "CA"): (36.7378, -119.7871),
    ("Irvine", "CA"): (33.6846, -117.8265),
    # Colorado
    ("Denver", "CO"): (39.7392, -104.9903),
    ("Colorado Springs", "CO"): (38.8339, -104.8214),
    ("Aurora", "CO"): (39.7294, -104.8319),
    ("Boulder", "CO"): (40.0150, -105.2705),
    ("Fort Collins", "CO"): (40.5853, -105.0844),
    # Connecticut
    ("Hartford", "CT"): (41.7658, -72.6734),
    ("New Haven", "CT"): (41.3083, -72.9279),
    # Delaware
    ("Wilmington", "DE"): (39.7391, -75.5398),
    # Florida
    ("Miami", "FL"): (25.7617, -80.1918),
    ("Orlando", "FL"): (28.5384, -81.3789),
    ("Tampa", "FL"): (27.9506, -82.4572),
    ("Jacksonville", "FL"): (30.3322, -81.6557),
    ("Fort Lauderdale", "FL"): (26.1224, -80.1373),
    # Georgia
    ("Atlanta", "GA"): (33.7490, -84.3880),
    ("Savannah", "GA"): (32.0835, -81.0998),
    ("Augusta", "GA"): (33.4735, -82.0105),
    # Hawaii
    ("Honolulu", "HI"): (21.3069, -157.8583),
    # Idaho
    ("Boise", "ID"): (43.6150, -116.2023),
    # Illinois
    ("Chicago", "IL"): (41.8781, -87.6298),
    ("Springfield", "IL"): (39.7817, -89.6501),
    # Indiana
    ("Indianapolis", "IN"): (39.7684, -86.1581),
    ("Fort Wayne", "IN"): (41.0793, -85.1394),
    # Iowa
    ("Des Moines", "IA"): (41.5868, -93.6250),
    ("Cedar Rapids", "IA"): (41.9779, -91.6656),
    # Kansas
    ("Wichita", "KS"): (37.6872, -97.3301),
    ("Overland Park", "KS"): (38.9822, -94.6708),
    # Kentucky
    ("Louisville", "KY"): (38.2527, -85.7585),
    ("Lexington", "KY"): (38.0406, -84.5037),
    # Louisiana
    ("New Orleans", "LA"): (29.9511, -90.0715),
    ("Baton Rouge", "LA"): (30.4515, -91.1871),
    ("Shreveport", "LA"): (32.5252, -93.7502),
    # Maine
    ("Portland", "ME"): (43.6591, -70.2568),
    # Maryland
    ("Baltimore", "MD"): (39.2904, -76.6122),
    ("Annapolis", "MD"): (38.9784, -76.4922),
    # Massachusetts
    ("Boston", "MA"): (42.3601, -71.0589),
    ("Cambridge", "MA"): (42.3736, -71.1097),
    ("Worcester", "MA"): (42.2626, -71.8023),
    ("Springfield", "MA"): (42.1015, -72.5898),
    # Michigan
    ("Detroit", "MI"): (42.3314, -83.0458),
    ("Grand Rapids", "MI"): (42.9634, -85.6681),
    ("Ann Arbor", "MI"): (42.2808, -83.7430),
    ("Lansing", "MI"): (42.7325, -84.5555),
    # Minnesota
    ("Minneapolis", "MN"): (44.9778, -93.2650),
    ("Saint Paul", "MN"): (44.9537, -93.0900),
    # Mississippi
    ("Jackson", "MS"): (32.2988, -90.1848),
    # Missouri
    ("Kansas City", "MO"): (39.0997, -94.5786),
    ("St. Louis", "MO"): (38.6270, -90.1994),
    ("Springfield", "MO"): (37.2089, -93.2923),
    # Montana
    ("Billings", "MT"): (45.7833, -108.5007),
    ("Missoula", "MT"): (46.8721, -113.9940),
    ("Bozeman", "MT"): (45.6769, -111.0429),
    # Nebraska
    ("Omaha", "NE"): (41.2565, -95.9345),
    ("Lincoln", "NE"): (40.8136, -96.7026),
    # Nevada
    ("Las Vegas", "NV"): (36.1699, -115.1398),
    ("Reno", "NV"): (39.5296, -119.8138),
    ("Henderson", "NV"): (36.0395, -114.9817),
    # New Hampshire
    ("Manchester", "NH"): (42.9956, -71.4548),
    # New Jersey
    ("Newark", "NJ"): (40.7357, -74.1724),
    ("Jersey City", "NJ"): (40.7282, -74.0776),
    ("Trenton", "NJ"): (40.2206, -74.7597),
    # New Mexico
    ("Albuquerque", "NM"): (35.0844, -106.6504),
    ("Santa Fe", "NM"): (35.6870, -105.9378),
    # New York
    ("New York", "NY"): (40.7128, -74.0060),
    ("Buffalo", "NY"): (42.8864, -78.8784),
    ("Rochester", "NY"): (43.1566, -77.6088),
    ("Albany", "NY"): (42.6526, -73.7562),
    ("Syracuse", "NY"): (43.0481, -76.1474),
    ("Ithaca", "NY"): (42.4440, -76.5019),
    # North Carolina
    ("Charlotte", "NC"): (35.2271, -80.8431),
    ("Raleigh", "NC"): (35.7796, -78.6382),
    ("Greensboro", "NC"): (36.0726, -79.7920),
    ("Asheville", "NC"): (35.5951, -82.5515),
    ("Durham", "NC"): (35.9940, -78.8986),
    # North Dakota
    ("Fargo", "ND"): (46.8772, -96.7898),
    # Ohio
    ("Columbus", "OH"): (39.9612, -82.9988),
    ("Cleveland", "OH"): (41.4993, -81.6944),
    ("Cincinnati", "OH"): (39.1031, -84.5120),
    ("Dayton", "OH"): (39.7589, -84.1916),
    # Oklahoma
    ("Oklahoma City", "OK"): (35.4676, -97.5164),
    ("Tulsa", "OK"): (36.1540, -95.9928),
    # Oregon
    ("Portland", "OR"): (45.5152, -122.6784),
    ("Eugene", "OR"): (44.0521, -123.0868),
    ("Salem", "OR"): (44.9429, -123.0351),
    ("Bend", "OR"): (44.0582, -121.3153),
    # Pennsylvania
    ("Philadelphia", "PA"): (39.9526, -75.1652),
    ("Pittsburgh", "PA"): (40.4406, -79.9959),
    ("Harrisburg", "PA"): (40.2732, -76.8867),
    # Rhode Island
    ("Providence", "RI"): (41.8240, -71.4128),
    # South Carolina
    ("Charleston", "SC"): (32.7765, -79.9311),
    ("Columbia", "SC"): (34.0007, -81.0348),
    ("Greenville", "SC"): (34.8526, -82.3940),
    # South Dakota
    ("Sioux Falls", "SD"): (43.5473, -96.7283),
    # Tennessee
    ("Nashville", "TN"): (36.1627, -86.7816),
    ("Memphis", "TN"): (35.1495, -90.0490),
    ("Knoxville", "TN"): (35.9606, -83.9207),
    # Texas
    ("Houston", "TX"): (29.7604, -95.3698),
    ("Dallas", "TX"): (32.7767, -96.7970),
    ("Austin", "TX"): (30.2672, -97.7431),
    ("San Antonio", "TX"): (29.4241, -98.4936),
    ("Fort Worth", "TX"): (32.7555, -97.3308),
    ("El Paso", "TX"): (31.7619, -106.4850),
    ("Lubbock", "TX"): (33.5779, -101.8552),
    # Utah
    ("Salt Lake City", "UT"): (40.7608, -111.8910),
    ("Provo", "UT"): (40.2338, -111.6585),
    ("Ogden", "UT"): (41.2230, -111.9738),
    ("Park City", "UT"): (40.6461, -111.4980),
    # Vermont
    ("Burlington", "VT"): (44.4759, -73.2121),
    # Virginia
    ("Virginia Beach", "VA"): (36.8529, -75.9780),
    ("Richmond", "VA"): (37.5407, -77.4360),
    ("Norfolk", "VA"): (36.8508, -76.2859),
    # Washington
    ("Seattle", "WA"): (47.6062, -122.3321),
    ("Spokane", "WA"): (47.6588, -117.4260),
    ("Tacoma", "WA"): (47.2529, -122.4443),
    ("Bellevue", "WA"): (47.6101, -122.2015),
    ("Olympia", "WA"): (47.0379, -122.9007),
    # West Virginia
    ("Charleston", "WV"): (38.3498, -81.6326),
    # Wisconsin
    ("Milwaukee", "WI"): (43.0389, -87.9065),
    ("Madison", "WI"): (43.0731, -89.4012),
    ("Green Bay", "WI"): (44.5133, -88.0133),
    # Wyoming
    ("Cheyenne", "WY"): (41.1400, -104.8203),
    ("Casper", "WY"): (42.8501, -106.3250),
    ("Jackson", "WY"): (43.4799, -110.7624),
    # District of Columbia
    ("Washington", "DC"): (38.9072, -77.0369),
}

# State-centroid fallback coordinates (used when city isn't in table)
_STATE_CENTROIDS: dict[str, tuple[float, float]] = {
    "AL": (32.7794, -86.8287),
    "AK": (64.0685, -152.2782),
    "AZ": (34.2744, -111.6602),
    "AR": (34.8938, -92.4426),
    "CA": (37.1841, -119.4696),
    "CO": (38.9972, -105.5478),
    "CT": (41.6219, -72.7273),
    "DE": (38.9896, -75.5050),
    "FL": (28.6305, -82.4497),
    "GA": (32.6415, -83.4426),
    "HI": (20.2927, -156.3737),
    "ID": (44.3509, -114.6130),
    "IL": (40.0417, -89.1965),
    "IN": (39.8942, -86.2816),
    "IA": (42.0751, -93.4960),
    "KS": (38.4937, -98.3804),
    "KY": (37.5347, -85.3020),
    "LA": (31.0689, -91.9968),
    "ME": (45.3695, -69.2428),
    "MD": (39.0550, -76.7909),
    "MA": (42.2596, -71.8083),
    "MI": (44.3467, -85.4102),
    "MN": (46.2807, -94.3053),
    "MS": (32.7364, -89.6678),
    "MO": (38.3566, -92.4580),
    "MT": (47.0527, -109.6333),
    "NE": (41.5378, -99.7951),
    "NV": (39.3289, -116.6312),
    "NH": (43.6805, -71.5811),
    "NJ": (40.1907, -74.6728),
    "NM": (34.4071, -106.1126),
    "NY": (43.2994, -74.2179),
    "NC": (35.5653, -79.3991),
    "ND": (47.4501, -100.4659),
    "OH": (40.2862, -82.7937),
    "OK": (35.5889, -97.4943),
    "OR": (43.9336, -120.5583),
    "PA": (40.8781, -77.7996),
    "RI": (41.6762, -71.5562),
    "SC": (33.9169, -80.8964),
    "SD": (44.4443, -100.2263),
    "TN": (35.8580, -86.3505),
    "TX": (31.4757, -99.3312),
    "UT": (39.3055, -111.6703),
    "VT": (44.0687, -72.6658),
    "VA": (37.5215, -78.8537),
    "WA": (47.3826, -120.4472),
    "WV": (38.6401, -80.6227),
    "WI": (44.6243, -89.9941),
    "WY": (42.9957, -107.5512),
    "DC": (38.9072, -77.0369),
}

# Normalized lookup: lowercase city name → original key
_NORMALIZED_LOOKUP: dict[tuple[str, str], tuple[str, str]] = {}
for (city, state), coord in _CITY_COORDINATES.items():
    _NORMALIZED_LOOKUP[(city.lower(), state.upper())] = (city, state)


class Geocoder:
    """Convert US addresses to (latitude, longitude) coordinates.

    In the current implementation, coordinates are resolved from a
    hardcoded table of 60+ major US cities.  If the city is not found,
    the geocoder falls back to the state centroid.  If the state is
    also unknown, it returns ``(None, None)``.

    Args:
        address: Dict with keys ``city`` and ``state`` (and optionally
                 ``address_line1``, ``zip_code`` which are ignored for now).

    Returns:
        ``(latitude, longitude)`` tuple, or ``(None, None)`` if the
        location cannot be resolved.

    Example::

        geo = Geocoder()
        lat, lng = geo.geocode({
            "address_line1": "123 Main St",
            "city": "Austin",
            "state": "TX",
            "zip_code": "78701",
        })
        # (30.2672, -97.7431)
    """

    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def geocode(self, address: dict[str, str]) -> tuple[float | None, float | None]:
        """Geocode a US address to lat/lng.

        Args:
            address: Dictionary containing at minimum:
                - ``city`` (str)
                - ``state`` (str) — 2-letter abbreviation

        Returns:
            Tuple of (latitude, longitude) as floats, or (None, None)
            if the location cannot be resolved.
        """
        city = (address.get("city") or "").strip()
        state = (address.get("state") or "").strip().upper()

        if not city or not state:
            self.logger.debug("Geocode skipped: missing city or state in address")
            return None, None

        # Strategy 1: Exact city match
        key = (city, state)
        if key in _CITY_COORDINATES:
            self.logger.debug("Geocoded %s, %s from city lookup", city, state)
            return _CITY_COORDINATES[key]

        # Strategy 2: Case-insensitive city match
        norm_key = (city.lower(), state)
        if norm_key in _NORMALIZED_LOOKUP:
            original_key = _NORMALIZED_LOOKUP[norm_key]
            self.logger.debug("Geocoded %s, %s from normalized city lookup", city, state)
            return _CITY_COORDINATES[original_key]

        # Strategy 3: State centroid fallback
        if state in _STATE_CENTROIDS:
            self.logger.debug(
                "City '%s' not in lookup; using %s state centroid", city, state
            )
            return _STATE_CENTROIDS[state]

        self.logger.warning("Unable to geocode: %s, %s — unknown location", city, state)
        return None, None

    def geocode_batch(
        self,
        addresses: list[dict[str, str]],
    ) -> list[tuple[float | None, float | None]]:
        """Geocode multiple addresses in sequence.

        Args:
            addresses: List of address dicts (same format as :meth:`geocode`).

        Returns:
            List of (lat, lng) tuples in the same order as *addresses*.
        """
        return [self.geocode(addr) for addr in addresses]

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    @property
    def city_count(self) -> int:
        """Number of cities in the lookup table."""
        return len(_CITY_COORDINATES)

    @property
    def state_count(self) -> int:
        """Number of states with centroid data."""
        return len(_STATE_CENTROIDS)

    def list_cities(self, state: str | None = None) -> list[str]:
        """Return all city names, optionally filtered by state."""
        state = (state or "").upper()
        return sorted(
            city for (city, st) in _CITY_COORDINATES.keys()
            if not state or st == state
        )

    def list_states(self) -> list[str]:
        """Return all state abbreviations with centroid data."""
        return sorted(_STATE_CENTROIDS.keys())
