from . import external, planner
from .errors import RouteError


def build_plan(start: str, finish: str, stop_penalty: float = 2.0) -> dict:
    s_lat, s_lon, s_name, c1 = external.geocode(start)
    f_lat, f_lon, f_name, c2 = external.geocode(finish)
    miles, hours, coords, c3 = external.route((s_lat, s_lon), (f_lat, f_lon))
    if miles < 1:
        raise RouteError("Start and finish are the same place.")

    samples = planner.sample_route(coords, miles)
    for corridor in (10, 25):                 # widen only if the narrow corridor cannot be driven
        try:
            stops = planner.plan(planner.stations_along(samples, corridor), miles, stop_penalty)
            break
        except RouteError:
            if corridor == 25:
                raise

    gallons = sum(s["gallons"] for s in stops)
    cost = sum(s["cost"] for s in stops)
    line = [[round(lon, 5), round(lat, 5)] for lat, lon, _ in samples]
    features = [{"type": "Feature", "properties": {"kind": "route"},
                 "geometry": {"type": "LineString", "coordinates": line}}]
    fuel_stops = []
    for n, s in enumerate(stops, 1):
        stop = {"order": n, "name": s["name"], "address": s["address"], "city": s["city"], "state": s["state"],
                "lat": s["lat"], "lon": s["lon"], "route_mile": round(s["mile"], 1),
                "price_per_gallon": round(s["price"], 3), "gallons": round(s["gallons"], 2),
                "cost": round(s["cost"], 2)}
        fuel_stops.append(stop)
        features.append({"type": "Feature", "properties": {"kind": "fuel_stop", **stop},
                         "geometry": {"type": "Point", "coordinates": [s["lon"], s["lat"]]}})

    return {
        "start": {"query": start, "matched": s_name, "lat": s_lat, "lon": s_lon},
        "finish": {"query": finish, "matched": f_name, "lat": f_lat, "lon": f_lon},
        "distance_miles": round(miles, 1),
        "duration_hours": round(hours, 1),
        "total_gallons": round(gallons, 2),
        "total_fuel_cost_usd": round(cost, 2),
        "fuel_stops": fuel_stops,
        "external_api_calls": c1 + c2 + c3,
        "route_geojson": {"type": "FeatureCollection", "features": features},
    }
