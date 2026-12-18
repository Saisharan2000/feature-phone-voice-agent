"""Caller location + nearest landmark.

A normal voice call does not carry the handset's GPS or cell-tower data to Twilio.
So location comes from a pluggable provider. The demo provider maps a registered
caller number to a fixed point (stand-in for the GPS ping / cell-tower lookup in the
design). A real deployment would plug a telco location API in here.
"""
from dataclasses import dataclass, field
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
    # Walking directions from the caller's start point, as a person would give them:
    # (Hindi spoken step, short English SMS step). Hand-written for the demo area.
    route: list = field(default_factory=list)


# Small offline sample dataset around Connaught Place, New Delhi (demo only, approximate).
# Landmarks are real; shops are made-up sample names.
PLACES = [
    Place("राजीव चौक मेट्रो स्टेशन", "Rajiv Chowk Metro Station", "landmark", 28.6328, 77.2197, [
        ("सामने वाली सड़क से इनर सर्कल की तरफ़ चलिए", "Walk to Inner Circle"),
        ("सेंट्रल पार्क के गेट तक पहुँचिए", "go to Central Park gate"),
        ("गेट के पास ही मेट्रो की सीढ़ियाँ हैं", "metro stairs by the gate"),
    ]),
    Place("सेंट्रल पार्क कनॉट प्लेस", "Central Park, Connaught Place", "landmark", 28.6315, 77.2167, [
        ("इनर सर्कल तक चलिए", "Walk to Inner Circle"),
        ("सड़क पार करते ही सामने पार्क है", "park is across the road"),
    ]),
    Place("जंतर मंतर", "Jantar Mantar", "landmark", 28.6271, 77.2166, [
        ("इनर सर्कल से संसद मार्ग पकड़िए", "From Inner Circle take Sansad Marg"),
        ("सीधे दक्षिण की ओर लगभग पाँच सौ मीटर चलिए", "go south ~500m"),
        ("जंतर मंतर का गेट सड़क किनारे दिखेगा", "gate is by the road"),
    ]),
    Place("शर्मा मेडिकल स्टोर", "Sharma Medical Store (sample)", "pharmacy", 28.6300, 77.2210, [
        ("मेन रोड पर निकलिए और इनर सर्कल तक जाइए", "Walk to main road, then Inner Circle"),
        ("बाराखंबा रोड की तरफ़ मुड़िए", "turn towards Barakhamba Rd"),
        ("बैंक एटीएम पार करके, बाईं ओर दूसरी दुकान", "past the ATM, 2nd shop on left"),
    ]),
    Place("सिटी अस्पताल", "City Hospital (sample)", "hospital", 28.6255, 77.2120, [
        ("इनर सर्कल से जनपथ पकड़िए", "From Inner Circle take Janpath"),
        ("पहले बड़े चौराहे तक सीधे चलिए", "straight to the first big crossing"),
        ("चौराहे से दाईं ओर, अस्पताल का बोर्ड दिखेगा", "turn right, hospital sign ahead"),
    ]),
    Place("गुप्ता किराना स्टोर", "Gupta Kirana Store (sample)", "grocery", 28.6340, 77.2150, [
        ("इनर सर्कल पर पहुँचिए", "Walk to Inner Circle"),
        ("मेट्रो गेट से आउटर सर्कल की तरफ़ चलिए", "from metro gate go to Outer Circle"),
        ("दाईं ओर पहली गली में, कोने की दुकान", "1st lane on right, corner shop"),
    ]),
    Place("बैंक एटीएम", "Bank ATM (sample)", "atm", 28.6322, 77.2185, [
        ("इनर सर्कल तक चलिए", "Walk to Inner Circle"),
        ("मेट्रो गेट के पास, बाईं ओर एटीएम है", "ATM on left near metro gate"),
    ]),
    Place("पुलिस चौकी", "Police Post (sample)", "police", 28.6290, 77.2140, [
        ("इनर सर्कल से जनपथ की तरफ़ चलिए", "From Inner Circle walk to Janpath"),
        ("पार्क का कोना पार कीजिए", "pass the park corner"),
        ("बाईं ओर नीली बत्ती वाली चौकी", "post on left, blue light"),
    ]),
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


SMS_MAX = 160  # one GSM-7 segment; Hindi (UCS-2) would cut this to 70, so the SMS is English


def directions_sms(place: Place, meters: int, max_len: int = SMS_MAX) -> str:
    """Short English SMS: name, distance, then as many steps as fit in one segment."""
    head = f"{place.name_en}, ~{meters}m: "
    steps = [en for _, en in place.route]
    for n in range(len(steps), 0, -1):
        body = head + " > ".join(steps[:n]) + "."
        if len(body) <= max_len:
            return body
    tail = f"maps {place.lat:.4f},{place.lon:.4f}"
    return (place.name_en + ", ~%dm. " % meters + tail)[:max_len]


def describe(point: Point, kind: str) -> dict:
    """Return a short Hindi answer with spoken directions, and a one-segment SMS body."""
    place, dist = nearest(point, kind)
    if place is None:
        return {"found": False, "speech": "माफ़ कीजिए, पास में ऐसी जगह नहीं मिली।", "sms": ""}
    meters = int(round(dist / 50.0) * 50) or 50
    direction = bearing_hi(point.lat, point.lon, place.lat, place.lon)
    speech = f"सबसे पास {place.name_hi} है, लगभग {meters} मीटर {direction} की तरफ़।"
    if place.route:
        steps = [hi for hi, _ in place.route]
        speech += " रास्ता: " + "। फिर ".join(steps) + "।"
    else:
        landmark, _ = nearest(point, "landmark")
        speech += f" {landmark.name_hi} के पास।"
    return {"found": True, "speech": speech, "sms": directions_sms(place, meters),
            "place": place.name_en, "meters": meters}
