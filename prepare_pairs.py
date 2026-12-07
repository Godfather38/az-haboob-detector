"""Build review sheets and a two-frame prototype manifest from real observations."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
WORK = DATA / "prototype"
FIELDS = ["split", "source", "event_group", "site", "view", "previous", "current", "label",
          "gap_seconds", "time_basis", "previous_media_seconds", "current_media_seconds"]
# Inspected portions of four licensed clips: (first current time, last, stride, playback gap).
# The original speed of the time-lapses is unknown. These are media times only.
WINDOWS = {
    "197194798": (0.8, 4.5, 0.8, 0.6),
    "61397788": (10.0, 18.0, 1.0, 0.8),
    "61397805": (1.0, 15.0, 1.0, 0.8),
    "61398122": (24.0, 345.0, 12.0, 2.0),
}


def relative(path):
    return path.relative_to(ROOT).as_posix()


def clip_frame(folder, second):
    target = WORK / "frames" / folder.name / f"{round(second*1000):07}.jpg"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{second:.3f}",
                        "-i", str(folder/"original.webm"), "-frames:v", "1", "-vf",
                        "scale=640:-2", str(target)], check=True)
    return relative(target)


def video_rows():
    rows = []
    for page_id, (first, end, stride, gap) in WINDOWS.items():
        folder = DATA / "supplemental-videos" / page_id
        group = json.loads((folder/"source.json").read_text(encoding="utf-8"))["event_group"]
        for i in range(math.floor((end-first)/stride)+1):
            current = round(first+i*stride, 3)
            previous = round(current-gap, 3)
            rows.append(dict(split="test" if page_id == "197194798" else "train",
                             source="video", event_group=group, site="", view=page_id,
                             previous=clip_frame(folder, previous), current=clip_frame(folder, current),
                             label=1, gap_seconds="", time_basis="media_playback",
                             previous_media_seconds=previous, current_media_seconds=current))
    return rows


def thumbnail(path):
    with Image.open(path) as im:
        return np.asarray(im.convert("L").resize((64, 36)), dtype=np.float32)


def capture_time(path):
    return datetime.strptime(path.parents[2].name + path.stem, "%Y-%m-%d%H%M%SZ")


def camera_rows():
    # Review one distinct pair per site. Prefer the gap closest to ten minutes.
    by_site = {}
    for directory in sorted(DATA.glob("20??-??-??/*/*")):
        shots = sorted(directory.glob("*.jpg"))
        for j, current in enumerate(shots):
            for previous in shots[:j]:
                gap = (capture_time(current) - capture_time(previous)).total_seconds()
                if gap <= 0 or gap > 660:
                    continue
                site, view = directory.parent.name, directory.name
                if site in by_site and abs(600-gap) >= abs(600-by_site[site]["gap_seconds"]):
                    continue
                a, b = thumbnail(previous), thumbnail(current)
                if np.mean(abs(a-b)) < 1.0 or b.std() < 10:
                    continue
                by_site[site] = dict(source="az511", event_group="",
                                     site=site, view=view, previous=relative(previous),
                                     current=relative(current), label="", gap_seconds=int(gap),
                                     time_basis="collector_utc", previous_media_seconds="",
                                     current_media_seconds="")
    def rank(row):
        return hashlib.sha256(("az-dust:"+row["site"]).encode()).digest()
    rows = sorted(by_site.values(), key=rank)[:96]
    for i, row in enumerate(rows):
        row["split"] = "test" if i % 4 == 0 else "train"
    return rows


def write_rows(name, rows):
    with (WORK / name).open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def contact_sheets(rows):
    for start in range(0, len(rows), 24):
        sheet = Image.new("RGB", (4*300, 6*112))
        draw = ImageDraw.Draw(sheet)
        for i, row in enumerate(rows[start:start+24]):
            x, y = (i%4)*300, (i//4)*112
            for j, key in enumerate(("previous", "current")):
                with Image.open(ROOT/row[key]) as im:
                    im.thumbnail((148, 84))
                    sheet.paste(im, (x + 149*j, y))
            draw.text((x, y+84), f"{start+i}: site {row['site']} | {row['gap_seconds']} s")
        sheet.save(WORK / f"camera-review-{start//24}.jpg", quality=90)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--accepted", type=Path,
                   help="Text file of reviewed camera candidate indices (one per line) with no visible dust")
    args = p.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if not args.accepted:
        rows = camera_rows()
        write_rows("camera-candidates.csv", rows)
        contact_sheets(rows)
        print(f"{len(rows)} camera pairs for visual review")
        return
    with (WORK/"camera-candidates.csv").open() as handle:
        candidates = list(csv.DictReader(handle))
    accepted = sorted(set(int(line) for line in args.accepted.read_text().splitlines() if line.strip()))
    rows = video_rows()
    for index in accepted:
        row = candidates[index]
        row["label"] = 0
        rows.append(row)
    daylight = WORK / "daylight-controls.csv"
    if daylight.exists():
        with daylight.open(encoding="utf-8-sig", newline="") as src:
            for row in csv.DictReader(src):
                if row["split"] != "test" or row["label"] != "0":
                    raise ValueError("Daylight controls must be held-out negatives")
                rows.append({key: row.get(key, "") for key in FIELDS})
    write_rows("pairs.csv", rows)
    print(f"Saved {len(rows)} two-frame examples")


if __name__ == "__main__":
    main()
