"""Collect enabled public AZ511 interstate camera views at two-minute intervals."""
import hashlib
import io
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image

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


OFFLINE_DIGESTS = {
    # AZ511 "No live camera feed" PNG.
    "e608c39b77e5480ce13682b571638e4246ff519dd6c79402c393db5e273aab19",
    # Crossed-camera icon, as served and as encoded in earlier local captures.
    "23f87fa28f6f815c78d68d5d3ab939e0025463e4dd61d28ab55bb4dacea0e8b5",
    "ab99e918cb7ed0b1624e86b8fbd35eb23f515d48607f788d778b141a1e88901d",
}


def is_offline_frame(body):
    return hashlib.sha256(body).hexdigest() in OFFLINE_DIGESTS


def capture(view):
    try:
        with urlopen(ROOT + view["url"], timeout=12) as response:
            body = response.read()
        if is_offline_frame(body):
            return "offline"
        with Image.open(io.BytesIO(body)) as source:
            if source.width > 640:
                height = max(1, round(640 * source.height / source.width))
                source = source.resize((640, height), Image.Resampling.LANCZOS)
            image = source.convert("RGB")
        now = datetime.now(timezone.utc)
        path = DATA / now.strftime("%Y-%m-%d") / str(view["site"]) / str(view["view"])
        path.mkdir(parents=True, exist_ok=True)
        target = path / now.strftime("%H%M%SZ.jpg")
        tmp = target.with_suffix(".tmp")
        image.save(tmp, format="JPEG", quality=80, optimize=True)
        tmp.replace(target)
        return "saved"
    except Exception as exc:
        logging.warning("view %s: %s", view["view"], exc)
        return "error"


def main():
    DATA.mkdir(exist_ok=True)
    logger = RotatingFileHandler(DATA / "collector.log", maxBytes=2_000_000, backupCount=2)
    logging.basicConfig(level=logging.INFO, handlers=[logger], format="%(asctime)s %(message)s")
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
            results = list(pool.map(capture, views))
            logging.info("Saved %d of %d views (%d offline, %d errors)",
                         results.count("saved"), len(views), results.count("offline"), results.count("error"))
            time.sleep(max(0, 120 - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
