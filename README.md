# Fuel route API

Django 6.1 API: give a start and finish in the USA and get the driving route, the cost-effective fuel
stops, and the total fuel cost (500 mile range, 10 mpg).

## Run

    python -m venv .venv
    .venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python manage.py runserver
    python manage.py test

Python 3.12+. No database and no API keys.

## Use

    GET  /api/route/?start=New York, NY&finish=Los Angeles, CA
    POST /api/route/        {"start": "Chicago, IL", "finish": "Dallas, TX"}

Inputs: `City, ST`, `lat,lon`, or a free-form US address. Optional `stop_penalty` (default 2).

The response has `total_fuel_cost_usd`, `total_gallons`, `fuel_stops`, `route_geojson` (route line plus
stop points) and `map_url`, which opens an interactive Leaflet / OpenStreetMap map.

## External calls

| Input | Calls |
|---|---|
| `City, ST` or `lat,lon` | 1 (OSRM route) |
| free-form addresses | up to 3 (2 x Nominatim + OSRM) |

Routes and geocodes are cached in memory, so `map_url` normally adds no calls.
The public OSRM server's speed varies and is most of the response time; point `OSRM_URL` at your own
instance for consistent speed.

## How stops are chosen

1. Stations are geocoded once, offline (`manage.py build_data`), from GeoNames city data.
2. The route is sampled every 2 miles and matched against a spatial grid of stations within 10 miles
   (25 if the route cannot otherwise be driven).
3. Dynamic programming finds the cheapest plan. At each stop it either fills the tank or buys just
   enough to reach the next stop. `stop_penalty` is a notional cost per stop that avoids stopping to
   save a few cents; it is never added to the reported total.

## Assumptions and limits

- The truck starts empty and pays for every gallon burned; the first fill is at a station within the
  first 50 miles of the route.
- Station positions are city centres (the price file has no coordinates), so detour miles are not counted.
- Where the file lists a station more than once, the lowest price is used.
- Canadian stations and a few unmatched towns are left out.

City data: [GeoNames](https://www.geonames.org/), CC BY 4.0.
For production set `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.
