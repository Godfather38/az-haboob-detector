"""Rank camera review windows using NOAA Storm Events and dated NWS public zones.

Example: python tag_events.py 2026
Install tagging dependencies with: pip install "pyshp>=3,<4" "shapely>=2,<3"
The CSV identifies candidates for visual review. Zone membership cannot prove dust in a frame.
"""

import argparse
import csv
import gzip
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import shapefile
from shapely import from_wkt
from shapely.geometry import shape

PROJECT = Path(__file__).resolve().parent
CATALOG = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"
ZONES = "https://www.weather.gov/gis/publiczones"
AGENT = "AZ-dust-camera-research/1.0 (https://github.com/Godfather38/az-haboob-detector)"
MONTHS = "ja fe mr ap my jn jl au se oc nv de".split()


def fetch(url):
    return urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=90)


def cached(url, folder):
    target = folder / url.rsplit("/", 1)[-1]
    if not target.exists():
        tmp = target.with_suffix(".part")
        with fetch(url) as stream, tmp.open("wb") as out:
            shutil.copyfileobj(stream, out)
        tmp.replace(target)
    return target


def zone_editions():
    with fetch(ZONES) as response:
        html = response.read().decode()
    editions = {}
    pattern = r'href="([^"]*/z_(\d{2})([a-z]{2})(\d{2})\.zip)"'
    for link, day, month, year in re.findall(pattern, html, re.I):
        date = datetime(2000 + int(year), MONTHS.index(month.lower()) + 1, int(day)).date()
        editions[date] = link if link.startswith("https://") else "https://www.weather.gov" + link
    if not editions:
        raise ValueError("NWS published no dated zone shapefiles")
    return editions


def zone_views(path, views):
    results = defaultdict(list)
    with shapefile.Reader(str(path)) as reader:
        for rec in reader.iterShapeRecords(fields=["STATE", "ZONE"]):
            if rec.record["STATE"] != "AZ":
                continue
            geom = shape(rec.shape.__geo_interface__)
            for view, point in views:
                if geom.covers(point):
                    results[int(rec.record["ZONE"])].append(view)
    return results


def timestamp(row, prefix):
    date = datetime.strptime(row[f"{prefix}_YEARMONTH"] + row[f"{prefix}_DAY"].zfill(2),
                             "%Y%m%d")
    hours, minutes = divmod(int(row[f"{prefix}_TIME"]), 100)
    offset = re.search(r"([+-]\d+)$", row["CZ_TIMEZONE"])
    if not offset:
        raise ValueError(f"Missing time zone offset for event {row['EVENT_ID']}")
    return (date + timedelta(hours=hours, minutes=minutes)).replace(
        tzinfo=timezone(timedelta(hours=int(offset.group(1)))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("year", type=int)
    parser.add_argument("--inventory", type=Path, default=PROJECT / "data/inventory.json")
    parser.add_argument("--output", type=Path, default=PROJECT / "data/events")
    args = parser.parse_args()
    dest = args.output
    dest.mkdir(parents=True, exist_ok=True)
    views = [(v, from_wkt(v["coordinates"]["geography"]["wellKnownText"]))
             for v in json.loads(args.inventory.read_text())]
    with fetch(CATALOG) as response:
        files = re.findall(rf'StormEvents_details-ftp_v1\.0_d{args.year}_c\d{{8}}\.csv\.gz',
                           response.read().decode())
    if not files:
        raise SystemExit(f"NOAA has no published Storm Events details for {args.year}")
    details = cached(CATALOG + max(files), dest)
    editions = zone_editions()
    mappings = {}
    output = dest / f"dust-candidates-{args.year}.csv"
    tmp = output.with_suffix(".tmp")
    counts = defaultdict(int)
    with gzip.open(details, "rt", encoding="utf-8-sig") as source, tmp.open(
            "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["event_id", "local_date", "start_utc", "end_utc", "cz_type",
                         "cz_name", "boundary_edition", "site", "view", "road", "source_file"])
        for row in csv.DictReader(source):
            if row["STATE"] != "ARIZONA" or row["EVENT_TYPE"] != "Dust Storm":
                continue
            counts["events"] += 1
            start, end = timestamp(row, "BEGIN"), timestamp(row, "END")
            day = start.date()
            edition = ""
            if row["CZ_TYPE"] == "Z":
                valid = [dt for dt in editions if dt <= day]
                if not valid:
                    counts["before_available_boundaries"] += 1
                    continue
                edition = max(valid)
                if edition not in mappings:
                    mappings[edition] = zone_views(cached(editions[edition], dest), views)
                matched = mappings[edition].get(int(row["CZ_FIPS"]), [])
            elif row["CZ_TYPE"] == "C":
                matched = [v for v, _ in views if (v.get("county") or "").upper() == row["CZ_NAME"]]
            else:
                raise ValueError(f"Unknown geographic unit {row['CZ_TYPE']}")
            if not matched:
                counts["no_corridor_camera"] += 1
                continue
            counts["matched_events"] += 1
            while day <= end.date():
                for view in matched:
                    writer.writerow([row["EVENT_ID"], day, start.astimezone(timezone.utc).isoformat(),
                                     end.astimezone(timezone.utc).isoformat(), row["CZ_TYPE"],
                                     row["CZ_NAME"], edition, view["site"], view["view"],
                                     view["road"], details.name])
                    counts["camera_day_windows"] += 1
                day += timedelta(days=1)
    tmp.replace(output)
    print(dict(counts), output)


if __name__ == "__main__":
    main()
