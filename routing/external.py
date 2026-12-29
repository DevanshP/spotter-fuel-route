"""The only code that touches the network."""
import re

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import RouteError
from .geo import near_us_place, norm_city, places, state_code

METERS_PER_MILE = 1609.344
HEADERS = {"User-Agent": "fuel-route-assessment/1.0"}
_session = requests.Session()


def _get_json(url: str, params: dict) -> tuple[int, object]:
    try:
        r = _session.get(url, params=params, headers=HEADERS, timeout=20)
        return r.status_code, r.json()
    except (requests.RequestException, ValueError) as exc:
        raise RouteError("The map service is unavailable, try again shortly.", 502) from exc


def geocode(text: str) -> tuple[float, float, str, int]:
    """Return (lat, lon, matched_name, external_calls). 'City, ST' and 'lat,lon' are resolved offline."""
    text = text.strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not near_us_place(lat, lon):
            raise RouteError(f"'{text}' is not a location in the USA.")
        return lat, lon, f"{lat}, {lon}", 0

    parts = [p.strip() for p in text.split(",") if p.strip()]
    if parts and parts[-1].lower().replace(".", "") in ("usa", "us", "united states"):
        parts.pop()
    if len(parts) == 2 and (code := state_code(parts[1])):
        hit = places().get((norm_city(parts[0]), code))
        if hit:
            return hit[0], hit[1], f"{parts[0]}, {code}", 0

    key = f"geo:{norm_city(text)}"
    if hit := cache.get(key):
        return (*hit, 0)
    status, body = _get_json(f"{settings.NOMINATIM_URL}/search",
                             {"q": text, "format": "jsonv2", "limit": 1, "countrycodes": "us"})
    if status != 200:
        raise RouteError("The geocoding service is unavailable, try again shortly.", 502)
    if not body:
        raise RouteError(f"Could not find '{text}' in the USA.")
    hit = (float(body[0]["lat"]), float(body[0]["lon"]), body[0].get("display_name", text))
    cache.set(key, hit, 86400)
    return (*hit, 1)


def route(start: tuple[float, float], finish: tuple[float, float]) -> tuple[float, float, list, int]:
    """One OSRM request. Returns (miles, hours, [[lon, lat], ...], external_calls)."""
    coords = f"{start[1]:.5f},{start[0]:.5f};{finish[1]:.5f},{finish[0]:.5f}"
    key = f"route:{coords}"
    if hit := cache.get(key):
        return (*hit, 0)
    status, body = _get_json(f"{settings.OSRM_URL}/route/v1/driving/{coords}",
                             {"overview": "full", "geometries": "geojson"})
    if status != 200 or not isinstance(body, dict) or body.get("code") != "Ok":
        no_route = isinstance(body, dict) and body.get("code") in ("NoRoute", "NoSegment")
        raise RouteError("No driving route between those points." if no_route
                         else "The routing service is unavailable, try again shortly.", 400 if no_route else 502)
    r = body["routes"][0]
    result = (r["distance"] / METERS_PER_MILE, r["duration"] / 3600, r["geometry"]["coordinates"])
    cache.set(key, result, 3600)
    return (*result, 1)
