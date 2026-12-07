"""Collect licensed Arizona dust videos for supplemental review.

Run python collect_videos.py --discover to include Commons video search results.
Originals and attribution live under data/supplemental-videos, apart from AZ511 stills.
Only reviewed event groups should enter a training split.
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API = "https://commons.wikimedia.org/w/api.php"
AGENT = "AZ-dust-camera-research/1.0 (https://github.com/Godfather38/az-haboob-detector)"
# Group by actual event date from the source description, including the Aug 11 event
# whose file metadata lists Aug 12. All frames from a video inherit its group.
EVENTS = {
    "File:Dust Storm on 7-5-2011.webm": "az-2011-07-05",
    "File:Phoenix Dust Storm - June 26, 2012.webm": "az-2012-06-26",
    "File:Phoenix DustStorm.webm": "az-2012-08-11",
    "File:North Phoenix Dust Storm 08-08-2025 - Wikimedia(1).webm": "az-2025-08-08",
}
LICENSES = re.compile(r"CC BY(?:-SA)? [1-4]\.0|CC0(?: 1\.0)?|Public domain", re.I)


def get(url):
    return urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=60)


def query(**params):
    with get(API + "?" + urlencode(dict(action="query", format="json", **params))) as response:
        return json.load(response).get("query", {})


def collect(title, folder):
    result = query(titles=title, prop="imageinfo", iiprop="url|size|sha1|mime|extmetadata")
    page = next(iter(result["pages"].values()))
    if "imageinfo" not in page:
        return False
    info = page["imageinfo"][0]
    meta = {k: v["value"] for k, v in info["extmetadata"].items()}
    if not info["mime"].startswith("video/") or not LICENSES.fullmatch(meta.get("LicenseShortName", "")):
        return False
    if info["size"] > 200 * 1024**2:
        return False
    dest = folder / str(page["pageid"])
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / ("original" + Path(title).suffix.lower())
    if not path.exists():
        tmp = path.with_suffix(".part")
        digest = hashlib.sha1()
        with get(info["url"]) as response, tmp.open("wb") as output:
            for chunk in iter(lambda: response.read(256*1024), b""):
                output.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != info["sha1"] or tmp.stat().st_size != info["size"]:
            raise ValueError(f"Original checksum or size mismatch: {title}")
        tmp.replace(path)
    else:
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha1").hexdigest() != info["sha1"]:
                raise ValueError(f"Source revision differs from existing download: {title}")
    record = dict(title=title, pageid=page["pageid"], source_page=info["descriptionurl"],
                  original_url=info["url"], sha1=info["sha1"], size=info["size"],
                  mime=info["mime"], event_group=EVENTS.get(title), attribution=meta,
                  retrieved_utc=datetime.now(timezone.utc).isoformat())
    manifest = dest / "source.json"
    tmp = manifest.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(manifest)
    print(path, record["event_group"] or "needs event review")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discover", action="store_true")
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).resolve().parent / "data/supplemental-videos")
    args = parser.parse_args()
    titles = set(EVENTS)
    if args.discover:
        for term in ("haboob Arizona", '"dust storm" Phoenix', '"dust storm" Tucson'):
            hits = query(list="search", srnamespace=6, srlimit=20,
                         srsearch=term + " filetype:video").get("search", [])
            titles.update(item["title"] for item in hits)
    print("Videos saved:", sum(collect(t, args.output) for t in sorted(titles)))


if __name__ == "__main__":
    main()
