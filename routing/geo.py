"""Offline geography: loads the two data files once per process."""
import csv
import math
import re
from functools import lru_cache

from django.conf import settings

EARTH_MILES = 3958.8
_ABBREV = {"saint": "st", "sainte": "ste", "fort": "ft", "mount": "mt"}

STATES = dict(zip(
    "alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois "
    "indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri "
    "montana nebraska nevada new_hampshire new_jersey new_mexico new_york north_carolina north_dakota ohio oklahoma "
    "oregon pennsylvania rhode_island south_carolina south_dakota tennessee texas utah vermont virginia washington "
    "west_virginia wisconsin wyoming district_of_columbia".replace("_", "~").split(),
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK "
    "OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()))
STATES = {name.replace("~", " "): code for name, code in STATES.items()}


def norm_city(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]+", " ", name.lower().replace("'", "")).split()
    return "".join(_ABBREV.get(w, w) for w in words)


def state_code(value: str) -> str | None:
    v = value.strip().lower().replace(".", "")
    if v.upper() in STATES.values():
        return v.upper()
    return STATES.get(v)


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_MILES * math.asin(math.sqrt(a))


def _rows(filename: str):
    with open(settings.BASE_DIR / "data" / filename, encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh)


@lru_cache(maxsize=1)
def places() -> dict[tuple[str, str], tuple[float, float]]:
    return {(r["city"], r["state"]): (float(r["lat"]), float(r["lon"])) for r in _rows("places.csv")}


@lru_cache(maxsize=1)
def stations() -> list[dict]:
    return [{**r, "price": float(r["price"]), "lat": float(r["lat"]), "lon": float(r["lon"])}
            for r in _rows("stations.csv")]


def near_us_place(lat: float, lon: float, miles: float = 50) -> bool:
    return any(abs(a - lat) < 1.5 and haversine(lat, lon, a, b) <= miles for a, b in places().values())
