"""Caller location + nearest landmark.

A normal voice call does not carry the handset's GPS or cell-tower data to Twilio.
So location comes from a pluggable provider. The demo provider maps a registered
caller number to a fixed point (stand-in for the GPS ping / cell-tower lookup in the
design). A real deployment would plug a telco location API in here.
"""
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt


@dataclass
class Point:
    lat: float
    lon: float
    source: str  # "gps", "cell_tower", "registered"
    accuracy_m: int


@dataclass
class Place:
    name_hi: str
    name_en: str
    kind: str  # landmark, pharmacy, hospital, grocery, atm, police
    lat: float
    lon: float


# Small offline sample dataset around Connaught Place, New Delhi (demo only, approximate).
# Landmarks are real; shops are made-up sample names.
PLACES = [
    Place("राजीव चौक मेट्रो स्टेशन", "Rajiv Chowk Metro Station", "landmark", 28.6328, 77.2197),
    Place("सेंट्रल पार्क कनॉट प्लेस", "Central Park, Connaught Place", "landmark", 28.6315, 77.2167),
    Place("जंतर मंतर", "Jantar Mantar", "landmark", 28.6271, 77.2166),
    Place("शर्मा मेडिकल स्टोर", "Sharma Medical Store (sample)", "pharmacy", 28.6300, 77.2210),
    Place("सिटी अस्पताल", "City Hospital (sample)", "hospital", 28.6255, 77.2120),
    Place("गुप्ता किराना स्टोर", "Gupta Kirana Store (sample)", "grocery", 28.6340, 77.2150),
    Place("बैंक एटीएम", "Bank ATM (sample)", "atm", 28.6322, 77.2185),
    Place("पुलिस चौकी", "Police Post (sample)", "police", 28.6290, 77.2140),
]

# Demo registry: caller number -> home point. Unknown callers get the default.
REGISTERED = {}
DEFAULT_POINT = Point(28.6310, 77.2190, "registered", 300)


def haversine_m(a_lat, a_lon, b_lat, b_lon) -> float:
    r = 6371000.0
    dlat, dlon = radians(b_lat - a_lat), radians(b_lon - a_lon)
    h = sin(dlat / 2) ** 2 + cos(radians(a_lat)) * cos(radians(b_lat)) * sin(dlon / 2) ** 2
    return 2 * r * asin(sqrt(h))


def bearing_hi(a_lat, a_lon, b_lat, b_lon) -> str:
    dy, dx = b_lat - a_lat, b_lon - a_lon
    ns = "उत्तर" if dy > 0 else "दक्षिण"
    ew = "पूर्व" if dx > 0 else "पश्चिम"
    if abs(dy) > 2 * abs(dx):
        return ns
    if abs(dx) > 2 * abs(dy):
        return ew
    return f"{ns}-{ew}"


def locate_caller(caller: str) -> Point:
    return REGISTERED.get(caller, DEFAULT_POINT)


def nearest(point: Point, kind: str):
    candidates = [p for p in PLACES if p.kind == kind]
    if not candidates:
        return None, None
    best = min(candidates, key=lambda p: haversine_m(point.lat, point.lon, p.lat, p.lon))
    return best, haversine_m(point.lat, point.lon, best.lat, best.lon)


def describe(point: Point, kind: str) -> dict:
    """Return a short Hindi answer for speech and a plain SMS body."""
    place, dist = nearest(point, kind)
    if place is None:
        return {"found": False, "speech": "माफ़ कीजिए, पास में ऐसी जगह नहीं मिली।", "sms": ""}
    landmark, _ = nearest(point, "landmark")
    meters = int(round(dist / 50.0) * 50) or 50
    direction = bearing_hi(point.lat, point.lon, place.lat, place.lon)
    speech = f"सबसे पास {place.name_hi} है, लगभग {meters} मीटर {direction} की तरफ़, {landmark.name_hi} के पास।"
    sms = (f"{place.name_hi} ({place.name_en})\n{meters} मी, {direction}\n"
           f"पास में: {landmark.name_hi}\nmaps: {place.lat:.4f},{place.lon:.4f}")
    return {"found": True, "speech": speech, "sms": sms, "place": place.name_en, "meters": meters}
