"""Score the latest true ten-minute AZ511 pair per view from completed local captures."""
import argparse
import csv
import hashlib
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import torch

from student import ROOT, WORK, load_student, pair_tensor, predict


def observed_at(path):
    return datetime.strptime(path.parents[2].name + path.stem,
                             "%Y-%m-%d%H%M%SZ").replace(tzinfo=timezone.utc)


def find_pairs(data_dir, since):
    views = defaultdict(list)
    for directory in data_dir.glob("20??-??-??"):
        day = datetime.strptime(directory.name, "%Y-%m-%d").date()
        if day < (since - timedelta(minutes=11)).date():
            continue
        for frame in directory.glob("*/*/*.jpg"):
            observed = observed_at(frame)
            if observed >= since - timedelta(minutes=11):
                views[frame.parent.parent.name, frame.parent.name].append((observed, frame))
    pairs = []
    for (site, view), shots in sorted(views.items()):
        shots.sort()
        current, frame = shots[-1]
        if current < since:
            continue
        eligible = [(abs(gap-600), prev, p, gap) for prev, p in shots[:-1]
                    if 540 <= (gap := int((current-prev).total_seconds())) <= 660]
        if eligible:
            _, prev, previous, gap = min(eligible)
            pairs.append(dict(site=site, view=view, previous=previous, current=frame,
                              previous_utc=prev.isoformat(), current_utc=current.isoformat(),
                              capture_gap_seconds=gap))
    return pairs


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").digest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--since", required=True, type=datetime.fromisoformat,
                   help="Earliest allowed current capture, including UTC offset")
    p.add_argument("--archive", type=Path, default=ROOT/"data")
    p.add_argument("--weights", type=Path, default=WORK/"efficientnet-b0-dust.pt")
    p.add_argument("--output", type=Path, default=WORK/"camera-inference.csv")
    args = p.parse_args()
    if args.since.tzinfo is None:
        p.error("--since requires an explicit time zone")
    pairs = find_pairs(args.archive, args.since)
    if not pairs:
        raise SystemExit("No views with captures 9-11 minutes apart after the cutoff")
    torch.set_num_threads(2)
    model = load_student(args.weights)
    predict(model, torch.zeros(1, 6, 160, 224, dtype=torch.uint8))
    torch.cuda.synchronize()
    start = time.perf_counter()
    for i in range(0, len(pairs), 16):
        group = pairs[i:i+16]
        batch = torch.stack([pair_tensor(row["previous"], row["current"]) for row in group])
        scores = predict(model, batch).cpu().tolist()
        for row, score in zip(group, scores):
            row["unchanged_file"] = digest(row["previous"]) == digest(row["current"])
            row["probability"] = score
            row["flagged"] = int(score >= 0.5)
    elapsed = time.perf_counter()-start
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=pairs[0].keys())
        writer.writeheader()
        writer.writerows(pairs)
    print(f"{len(pairs)} views in {elapsed:.2f}s including image I/O, "
          f"{sum(r['flagged'] for r in pairs)} flagged, "
          f"{sum(r['unchanged_file'] for r in pairs)} unchanged pairs")


if __name__ == "__main__":
    main()
