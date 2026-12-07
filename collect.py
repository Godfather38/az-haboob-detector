"""Collect enabled public AZ511 interstate camera views at two-minute intervals."""
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = "https://az511.gov"
DATA = Path(__file__).resolve().parent / "data"


def inventory():
    offset = 0
    views = {}
    while True:
        payload = dict(draw=1, start=offset, length=100, columns=[], order=[],
                       search={"value": "", "regex": False})
        req = Request(ROOT + "/List/GetData/Cameras", json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
        with urlopen(req, timeout=30) as response:
            page = json.load(response)
        for site in page["data"]:
            if not re.fullmatch(r"I[- ]?(8|10|17)", site["roadway"].strip(), re.I):
                continue
            for view in site["images"]:
                if not view.get("blocked") and not view.get("disabled") and view.get("imageUrl"):
                    views[view["id"]] = dict(site=site["id"], view=view["id"],
                        road=site["roadway"], county=site.get("county"), location=site["location"],
                        coordinates=site.get("latLng"), url=view["imageUrl"])
        offset += len(page["data"])
        if offset >= page["recordsTotal"]:
            break
        if not page["data"]:
            raise ValueError("Incomplete inventory")
    if not views:
        raise ValueError("Empty corridor inventory")
    tmp = DATA / "inventory.tmp"
    tmp.write_text(json.dumps(list(views.values()), indent=2), encoding="utf8")
    tmp.replace(DATA / "inventory.json")
    return list(views.values())


def capture(view):
    try:
        with urlopen(ROOT + view["url"], timeout=12) as response:
            body = response.read()
        if body.startswith(b"\xff\xd8") and body.endswith(b"\xff\xd9"):
            ext = "jpg"
        elif body.startswith(b"\x89PNG\r\n\x1a\n"):
            ext = "png"
        else:
            raise ValueError("No complete JPEG or PNG")
        now = datetime.now(timezone.utc)
        path = DATA / now.strftime("%Y-%m-%d") / str(view["site"]) / str(view["view"])
        path.mkdir(parents=True, exist_ok=True)
        target = path / now.strftime(f"%H%M%SZ.{ext}")
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(target)
        return 1
    except Exception as exc:
        logging.warning("view %s: %s", view["view"], exc)
        return 0


def main():
    DATA.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    views = []
    refresh = 0
    with ThreadPoolExecutor(8) as pool:
        while True:
            started = time.monotonic()
            if started >= refresh:
                try:
                    views = inventory()
                    refresh = started + 21600
                except Exception:
                    logging.exception("Inventory refresh failed")
            saved = sum(pool.map(capture, views))
            logging.info("Saved %d of %d camera views", saved, len(views))
            time.sleep(max(0, 120 - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
