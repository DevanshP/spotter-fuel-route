"""Pick fuel stops along a route. Pure functions: no Django, no network."""
from collections import defaultdict

from .errors import RouteError
from .geo import haversine, stations

RANGE_MILES = 500.0
MPG = 10.0
SAMPLE_MILES = 2.0
CELL = 0.25           # degrees, about 17 miles of latitude


def sample_route(coords: list, total_miles: float) -> list[tuple[float, float, float]]:
    """Thin the geometry to (lat, lon, mile) roughly every SAMPLE_MILES."""
    out = [(coords[0][1], coords[0][0], 0.0)]
    mile, last = 0.0, 0.0
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:]):
        step = haversine(lat1, lon1, lat2, lon2)
        # long straight segments are split so no station is missed between vertices
        pieces = int(step // SAMPLE_MILES) + 1
        for i in range(1, pieces + 1):
            m = mile + step * i / pieces
            if m - last >= SAMPLE_MILES:
                t = i / pieces
                out.append((lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t, m))
                last = m
        mile += step
    out.append((coords[-1][1], coords[-1][0], mile))
    # scale straight-line miles to the road distance reported by the router
    scale = total_miles / mile if mile else 1.0
    return [(a, b, m * scale) for a, b, m in out]


def stations_along(samples: list, corridor_miles: float) -> list[dict]:
    """Stations within corridor_miles of the route, each tagged with its route mile."""
    grid = defaultdict(list)
    for lat, lon, mile in samples:
        grid[(int(lat // CELL), int(lon // CELL))].append((lat, lon, mile))
    reach_lat = int(corridor_miles / 17) + 1
    reach_lon = reach_lat + 1
    found = []
    for s in stations():
        cy, cx = int(s["lat"] // CELL), int(s["lon"] // CELL)
        best = None
        for dy in range(-reach_lat, reach_lat + 1):
            for dx in range(-reach_lon, reach_lon + 1):
                for lat, lon, mile in grid.get((cy + dy, cx + dx), ()):
                    d = haversine(s["lat"], s["lon"], lat, lon)
                    if d <= corridor_miles and (best is None or d < best[0]):
                        best = (d, mile)
        if best:
            found.append({**s, "off_route": best[0], "mile": best[1]})
    return sorted(found, key=lambda s: (s["mile"], s["price"]))


def plan(candidates: list[dict], total_miles: float, stop_penalty: float = 0.0,
         max_range: float = RANGE_MILES, mpg: float = MPG) -> list[dict]:
    """Cheapest refuelling plan by dynamic programming.

    The truck starts empty and buys every gallon it burns. In an optimal plan each stop either fills
    the tank, or buys just enough to arrive empty at the next stop (or the finish). So the only fuel
    levels to consider on arrival are "empty" and "full minus the distance from the previous stop".

    stop_penalty is a notional dollar cost per stop: it avoids many tiny top-ups that save cents.
    It affects which plan is chosen, never the money reported.
    """
    # Stations at the same point of the route: only the cheapest can matter.
    best_by_mile: dict[int, dict] = {}
    for s in candidates:
        k = round(s["mile"])
        if s["mile"] < total_miles and (k not in best_by_mile or s["price"] < best_by_mile[k]["price"]):
            best_by_mile[k] = s
    nodes = [best_by_mile[k] for k in sorted(best_by_mile)]
    if not nodes:
        raise RouteError("No fuel stations found near this route.", 422)
    if nodes[0]["mile"] > 50:
        raise RouteError("No fuel station within the first 50 miles of the route.", 422)
    # The first fill happens at the start of the trip.
    miles = [0.0] + [n["mile"] for n in nodes[1:]] + [total_miles]
    end = len(miles) - 1

    # state (stop index, miles of fuel on arrival) -> (objective, previous state, gallons bought there)
    states: list[dict] = [dict() for _ in miles]
    states[0][0.0] = (0.0, None, 0.0)

    def relax(j, fuel, cost, prev, gallons):
        fuel = round(fuel, 3)
        if fuel not in states[j] or cost < states[j][fuel][0]:
            states[j][fuel] = (cost, prev, gallons)

    for i in range(end):
        price = nodes[i]["price"]
        for fuel, (cost, _, _) in states[i].items():
            for j in range(i + 1, end + 1):
                dist = miles[j] - miles[i]
                if dist > max_range:
                    break
                if fuel <= dist:                      # buy just enough to arrive empty
                    gal = (dist - fuel) / mpg
                    relax(j, 0.0, cost + gal * price + (stop_penalty if gal else 0), (i, fuel), gal)
                if j != end:                          # fill the tank
                    gal = (max_range - fuel) / mpg
                    if gal > 0:
                        relax(j, max_range - dist, cost + gal * price + stop_penalty, (i, fuel), gal)

    if not states[end]:
        raise RouteError(f"There is a gap of more than {max_range:.0f} miles without a fuel station.", 422)

    stops = []
    key = (end, min(states[end], key=lambda f: states[end][f][0]))
    while True:
        _, prev, gallons = states[key[0]][key[1]]
        if prev is None:
            break
        if gallons > 1e-6:
            stops.append({**nodes[prev[0]], "mile": miles[prev[0]], "gallons": gallons,
                          "cost": gallons * nodes[prev[0]]["price"]})
        key = prev
    return stops[::-1]
