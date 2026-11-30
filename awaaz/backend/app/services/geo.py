from __future__ import annotations

import json
import math
import threading
import time
import urllib.parse
import urllib.request
from urllib.error import URLError

from app.core.config import settings
from app.services import Address, DemoWard, GeoResult


NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "AWAAZ-hackathon"
JURISDICTION = "Example District"
MIN_REQUEST_INTERVAL = 1.0
EARTH_RADIUS_KM = 6371.0088
SIMULATION_DISTANCE_KM = 25.0

WARD_OFFSETS: tuple[tuple[float, float], ...] = (
    (-0.0120, -0.0180),
    (0.0105, -0.0150),
    (-0.0080, 0.0165),
    (0.0090, 0.0140),
    (0.0005, -0.0045),
)

_rate_lock = threading.Lock()
_last_request = 0.0


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def demo_wards() -> list[DemoWard]:
    return [
        DemoWard(
            ward_id=f"ward-{index}",
            name=f"Ward {index}",
            lat=settings.demo_center_lat + lat_offset,
            lng=settings.demo_center_lng + lng_offset,
        )
        for index, (lat_offset, lng_offset) in enumerate(WARD_OFFSETS, start=1)
    ]


def list_demo_wards() -> list[dict]:
    return [
        {"ward_id": ward.ward_id, "name": ward.name, "lat": ward.lat, "lng": ward.lng}
        for ward in demo_wards()
    ]


def nearest_ward(lat: float, lng: float) -> tuple[DemoWard, float]:
    wards = demo_wards()
    distances = [haversine_km(lat, lng, ward.lat, ward.lng) for ward in wards]
    index = min(range(len(wards)), key=distances.__getitem__)
    return wards[index], distances[index]


def _throttle() -> None:
    global _last_request
    with _rate_lock:
        now = time.monotonic()
        wait = MIN_REQUEST_INTERVAL - (now - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def _reverse_geocode(lat: float, lng: float) -> Address | None:
    query = urllib.parse.urlencode(
        {"format": "jsonv2", "lat": f"{lat:.6f}", "lon": f"{lng:.6f}", "addressdetails": 1, "zoom": 18}
    )
    request = urllib.request.Request(
        f"{NOMINATIM_URL}?{query}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        method="GET",
    )
    try:
        _throttle()
        with urllib.request.urlopen(request, timeout=4) as response:
            payload = json.loads(response.read(200_000).decode("utf-8"))
        raw = payload.get("address", {})
        if not isinstance(raw, dict):
            return None
        road = raw.get("road") or raw.get("pedestrian") or raw.get("footway") or ""
        suburb = raw.get("suburb") or raw.get("neighbourhood") or raw.get("quarter") or ""
        city = raw.get("city") or raw.get("town") or raw.get("village") or raw.get("municipality") or ""
        state = raw.get("state") or raw.get("region") or ""
        postcode = raw.get("postcode") or ""
        return Address(
            road=str(road), suburb=str(suburb), city=str(city),
            state=str(state), postcode=str(postcode),
        )
    except (URLError, ValueError, KeyError, TypeError, TimeoutError, OSError):
        return None


def resolve_location(lat: float, lng: float, *, geocode: bool = True) -> GeoResult:
    if not math.isfinite(lat) or not math.isfinite(lng):
        raise ValueError("Latitude and longitude must be finite numbers.")
    if not -90 <= lat <= 90 or not -180 <= lng <= 180:
        raise ValueError("Latitude must be between -90 and 90; longitude between -180 and 180.")

    address = _reverse_geocode(lat, lng) if geocode else None
    ward, distance_km = nearest_ward(lat, lng)
    return GeoResult(
        lat=lat,
        lng=lng,
        address=address or Address(),
        ward_id=ward.ward_id,
        jurisdiction=JURISDICTION,
        distance_km=round(distance_km, 3),
        simulated_routing=distance_km > SIMULATION_DISTANCE_KM,
        source="nominatim" if address else "offline",
    )
