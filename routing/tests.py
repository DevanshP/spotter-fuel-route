import itertools
import random
from unittest.mock import patch

from django.test import SimpleTestCase

from .errors import RouteError
from .external import geocode
from .planner import plan


def station(mile, price):
    return {"mile": mile, "price": price, "name": f"s{mile}"}


def greedy_cost(nodes, total):
    """Independent textbook solution for the pure cheapest-fuel problem, used to check the DP."""
    fuel, cost = 0.0, 0.0
    points = [(s["mile"], s["price"]) for s in nodes] + [(total, 0.0)]
    for i, (mile, price) in enumerate(points[:-1]):
        ahead = [(m, p) for m, p in points[i + 1:] if m - mile <= 500]
        cheaper = next((m for m, p in ahead if p < price), None)
        target = cheaper - mile if cheaper is not None else 500
        buy = max(0.0, target - fuel)
        cost += buy / 10 * price
        fuel += buy - (points[i + 1][0] - mile)
    return cost


class PlannerTests(SimpleTestCase):
    def test_short_trip_buys_exactly_what_it_burns(self):
        stops = plan([station(0, 3.0)], 200)
        self.assertEqual(len(stops), 1)
        self.assertAlmostEqual(stops[0]["gallons"], 20)

    def test_waits_for_cheaper_station(self):
        stops = plan([station(0, 4.0), station(300, 3.0)], 600)
        self.assertAlmostEqual(sum(s["cost"] for s in stops), 30 * 4 + 30 * 3)

    def test_never_exceeds_range_and_covers_trip(self):
        stops = plan([station(m, 3.0 + (m % 7) / 10) for m in range(0, 2800, 90)], 2800)
        fuel, last = 0.0, 0.0
        for s in stops:
            fuel -= s["mile"] - last
            self.assertGreaterEqual(fuel, -1e-3)
            fuel += s["gallons"] * 10
            self.assertLessEqual(fuel, 500 + 1e-3)
            last = s["mile"]
        self.assertGreaterEqual(fuel - (2800 - last), -1e-3)

    def test_matches_greedy_optimum_on_random_routes(self):
        rng = random.Random(1)
        for _ in range(200):
            miles = [0, *sorted(rng.sample(range(1, 2000), 30))]
            nodes = [station(m, round(rng.uniform(2.5, 4.5), 3)) for m in miles]
            gaps = [b - a for a, b in itertools.pairwise([*miles, 2000])]
            if max(gaps) > 500:
                continue
            self.assertAlmostEqual(sum(s["cost"] for s in plan(nodes, 2000)), greedy_cost(nodes, 2000), places=4)

    def test_stop_penalty_removes_tiny_topups(self):
        nodes = [station(0, 3.00), station(10, 2.99), station(20, 2.98)]
        self.assertEqual(len(plan(nodes, 400)), 3)
        self.assertEqual(len(plan(nodes, 400, stop_penalty=2)), 1)

    def test_gap_longer_than_range_is_an_error(self):
        with self.assertRaises(RouteError):
            plan([station(0, 3.0)], 900)


class ApiTests(SimpleTestCase):
    def test_missing_input(self):
        self.assertEqual(self.client.get("/api/route/").status_code, 400)

    def test_bad_penalty(self):
        r = self.client.get("/api/route/", {"start": "a", "finish": "b", "stop_penalty": "nan"})
        self.assertEqual(r.status_code, 400)

    def test_city_state_needs_only_one_external_call(self):
        # Fake OSRM with a straight line so the test is offline.
        body = {"code": "Ok", "routes": [{"distance": 390 * 1609.344, "duration": 21600, "geometry": {
            "coordinates": [[-87.65, 41.85], [-90.2, 38.63], [-90.05, 35.15]]}}]}
        with patch("routing.external._get_json", return_value=(200, body)) as call:
            r = self.client.post("/api/route/", {"start": "Chicago, IL", "finish": "Memphis, TN"},
                                 content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(r.json()["external_api_calls"], 1)
        self.assertAlmostEqual(r.json()["total_gallons"], 39, delta=0.1)

class GeocodeTests(SimpleTestCase):
    def test_big_cities_resolve_offline(self):
        for name in ("New York, NY", "Los Angeles, CA", "Saint Louis, MO", "Fort Worth, Texas"):
            self.assertEqual(geocode(name)[3], 0, name)
