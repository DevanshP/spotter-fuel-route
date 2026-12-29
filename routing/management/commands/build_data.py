"""One-off: turn the GeoNames US dump + the fuel price CSV into data/places.csv and data/stations.csv.

    python manage.py build_data --geonames path/to/US.zip   (https://download.geonames.org/export/dump/US.zip)

The output is committed, so you only need this if the price file changes.
"""
import csv
import io
import zipfile

from django.conf import settings
from django.core.management.base import BaseCommand

from routing.geo import norm_city


class Command(BaseCommand):
    help = "Build the offline geocoding and station files"

    def add_arguments(self, parser):
        parser.add_argument("--geonames", required=True)

    def handle(self, *args, **opts):
        data = settings.BASE_DIR / "data"
        places: dict[tuple[str, str], tuple[int, int, float, float]] = {}

        def keep(name, state, rank, pop, lat, lon):
            key = (norm_city(name), state)
            if key[0] and (key not in places or (rank, pop) > places[key][:2]):
                places[key] = (rank, pop, lat, lon)

        with zipfile.ZipFile(opts["geonames"]) as z, z.open("US.txt") as raw:
            for line in io.TextIOWrapper(raw, encoding="utf-8"):
                f = line.rstrip("\n").split("\t")
                # f[6] feature class, f[7] code, f[10] state, f[14] population
                if f[6] == "P":
                    rank = 3
                elif f[7] in ("ADM3", "ADM4"):   # townships: some truck stops use these names
                    rank = 1
                else:
                    continue
                for name in (f[1], f[2]):
                    keep(name, f[10], rank, int(f[14] or 0), float(f[4]), float(f[5]))
                    # "New York City" must also match "New York"; a real place of that name still wins.
                    if f[6] == "P" and name.endswith(" City"):
                        keep(name.removesuffix(" City"), f[10], 2, int(f[14] or 0), float(f[4]), float(f[5]))

        with open(data / "places.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["city", "state", "population", "lat", "lon"])
            for (city, state), (_, pop, lat, lon) in sorted(places.items()):
                w.writerow([city, state, pop, f"{lat:.4f}", f"{lon:.4f}"])

        stations: dict[str, dict] = {}
        skipped = set()
        with open(data / "fuel-prices-for-be-assessment.csv", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                sid = row["OPIS Truckstop ID"]
                hit = places.get((norm_city(row["City"]), row["State"].strip()))
                if not hit:
                    skipped.add(sid)
                    continue
                price = float(row["Retail Price"])
                # The file repeats some stations with several prices: keep the lowest.
                if sid not in stations or price < stations[sid]["price"]:
                    stations[sid] = {"id": sid, "name": row["Truckstop Name"].strip(),
                                     "address": row["Address"].strip(), "city": row["City"].strip(),
                                     "state": row["State"].strip(), "price": price,
                                     "lat": f"{hit[2]:.4f}", "lon": f"{hit[3]:.4f}"}

        with open(data / "stations.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["id", "name", "address", "city", "state", "price", "lat", "lon"])
            w.writeheader()
            w.writerows(stations.values())
        self.stdout.write(f"places: {len(places)}  stations: {len(stations)}  "
                          f"not geocoded (incl. Canada): {len(skipped - stations.keys())}")
