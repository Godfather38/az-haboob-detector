"""Estimate a dust front's along-track speed and arrival from two camera onsets."""
import argparse
import csv
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sites(inventory):
    result = {}
    for item in inventory:
        wkt = item["coordinates"]["geography"]["wellKnownText"]
        match = re.fullmatch(r"POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)", wkt)
        if match:
            lon, lat = map(float, match.groups())
            result[str(item["site"])] = (item["road"], lat, lon)
    return result


def estimate(cameras, places, first, second, start, end, width_km, horizon_min):
    road, lat, lon = cameras[second]
    previous_road, first_lat, first_lon = cameras[first]
    minutes = (end - start).total_seconds() / 60
    if first == second or road != previous_road or minutes <= 0:
        raise ValueError("Use two distinct sites on one road in chronological order.")
    # Local tangent-plane approximation, referenced to the second site.
    def offset(y, x):
        return ((x - lon) * 111.195 * math.cos(math.radians(lat)), (y - lat) * 111.195)

    west, south = offset(first_lat, first_lon)
    distance = math.hypot(west, south)
    if distance < 0.1:
        raise ValueError("The two sites are too close to determine a direction.")
    east, north = -west / distance, -south / distance
    speed = distance / minutes
    targets = [(f"camera {key}", y, x) for key, (r, y, x) in cameras.items()
               if r == road and key not in (first, second)]
    targets.extend(places)
    arrivals = []
    for name, y, x in targets:
        dx, dy = offset(y, x)
        ahead = dx * east + dy * north
        cross = abs(dx * north - dy * east)
        eta = ahead / speed
        if 0 < eta <= horizon_min and cross <= width_km:
            arrivals.append((eta, name, cross))
    return {"road": road, "speed_kmh": round(speed * 60, 1),
            "arrivals": [{"target": name, "minutes": round(eta, 1),
                          "cross_track_km": round(cross, 1),
                          "time": (end + timedelta(minutes=eta)).isoformat()}
                         for eta, name, cross in sorted(arrivals)]}


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise argparse.ArgumentTypeError("Include UTC Z or a numeric timezone offset.")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("first_site")
    p.add_argument("first_time", type=timestamp)
    p.add_argument("second_site")
    p.add_argument("second_time", type=timestamp)
    p.add_argument("--inventory", type=Path, default=ROOT / "data/inventory.json")
    p.add_argument("--places", type=Path, default=ROOT / "data/az_places.txt")
    p.add_argument("--width-km", type=float, default=10)
    p.add_argument("--horizon-min", type=float, default=60)
    a = p.parse_args()
    cameras = sites(json.loads(a.inventory.read_text()))
    with a.places.open(encoding="utf-8-sig") as file:
        places = [(r["NAME"], float(r["INTPTLAT"]), float(r["INTPTLONG"]))
                  for r in csv.DictReader(file, delimiter="|")]
    print(json.dumps(estimate(cameras, places, a.first_site, a.second_site, a.first_time,
                              a.second_time, a.width_km, a.horizon_min), indent=2))


if __name__ == "__main__":
    main()
