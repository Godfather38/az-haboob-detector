"""Fetch four visually reviewed, static daytime control photos from Commons."""
import csv
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

IDS = (1831294, 10873679, 70178526, 150609359)
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "prototype"
HEADER = {"User-Agent": "ArizonaDustResearch/1.0 (https://github.com/Godfather38/az-haboob-detector)"}


def fetch(url):
    with urlopen(Request(url, headers=HEADER), timeout=45) as response:
        return response.read()


def main():
    folder = DATA / "daylight"
    folder.mkdir(parents=True, exist_ok=True)
    url = ("https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo"
           "&iiprop=url%7Cextmetadata%7Csha1&iiurlwidth=640&format=json&formatversion=2&pageids="
           + "%7C".join(map(str, IDS)))
    pages = json.loads(fetch(url))["query"]["pages"]
    if {page["pageid"] for page in pages} != set(IDS):
        raise ValueError("Missing Commons control photo")
    licenses = []
    rows = []
    for page in pages:
        ident = page["pageid"]
        info = page["imageinfo"][0]
        path = folder / f"{ident}.jpg"
        body = fetch(info.get("thumburl") or info["url"])
        path.write_bytes(body)
        meta = info["extmetadata"]
        licenses.append(dict(id=ident, title=page["title"], source=info["descriptionurl"],
                             artist=meta["Artist"]["value"], license=meta["LicenseShortName"]["value"],
                             license_url=meta.get("LicenseUrl", {}).get("value"), original=info["url"],
                             original_sha1=info["sha1"], sha256=hashlib.sha256(body).hexdigest()))
        relative = path.relative_to(ROOT).as_posix()
        rows.append(dict(split="test", source="commons_daylight", event_group=f"commons-{ident}",
                         site=f"commons-{ident}", view=ident, previous=relative, current=relative,
                         label=0, gap_seconds="", time_basis="static_control"))
    (folder / "licenses.json").write_text(json.dumps(licenses, indent=2), encoding="utf8")
    with (DATA / "daylight-controls.csv").open("w", newline="", encoding="utf8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
