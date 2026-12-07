"""Preloaded zero-shot dust baseline, with a one-pass test-manifest command."""
import argparse
import csv
import json
import sys
from pathlib import Path

import clip
import torch
from PIL import Image
from torch.nn.functional import normalize

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "data" / "models" / "clip"
DUST = [
    "A large wall of blowing desert dust approaching the camera.",
    "A dust storm with a dense brown cloud obscuring the landscape.",
    "A road with reduced visibility in a sandstorm.",
]
CLEAR = [
    "A clear view of a road in ordinary weather.",
    "A dark road at night lit by headlights and streetlights.",
    "An ordinary desert landscape in sunset glare.",
    "Visibility reduced by rain, fog, or haze.",
]


class DustBaseline:
    """Create once at startup. score_pairs accepts batched (previous, current) paths."""

    @torch.inference_mode()
    def __init__(self, cache=CACHE, device="cuda"):
        self.device = torch.device(device)
        self.model, self.preprocess = clip.load("ViT-B/32", device=device, download_root=str(cache))
        self.model.eval()
        tokens = clip.tokenize(DUST + CLEAR).to(self.device)
        self.text = normalize(self.model.encode_text(tokens).float(), dim=-1)
        self.scale = self.model.logit_scale.exp().float()
        warmup = torch.zeros(1, 3, 224, 224, device=device)
        self.model.encode_image(warmup)
        if self.device.type == "cuda":
            torch.cuda.synchronize(self.device)

    @torch.inference_mode()
    def score_pairs(self, pairs, batch_size=16):
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        results = []
        for offset in range(0, len(pairs), batch_size):
            images = []
            for previous, current in pairs[offset:offset + batch_size]:
                for path in (previous, current):
                    with Image.open(path) as image:
                        images.append(self.preprocess(image))
            features = normalize(self.model.encode_image(torch.stack(images).to(self.device)).float(), dim=-1)
            similarity = features @ self.text.T
            # Each class competes through its best-matching description.
            margin = similarity[:, :len(DUST)].amax(1) - similarity[:, len(DUST):].amax(1)
            scores = (margin * self.scale).sigmoid().reshape(-1, 2).tolist()
            for previous_score, current_score in scores:
                results.append(dict(previous_score=previous_score, score=current_score,
                                    dust=current_score >= 0.5))
        return results


def evaluate(model, manifest, output):
    with manifest.open(encoding="utf-8-sig", newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["split"] == "test"]
    if not rows:
        raise ValueError("Manifest has no test rows")
    predictions = model.score_pairs([(ROOT / r["previous"], ROOT / r["current"]) for r in rows])
    counts = dict(tp=0, tn=0, fp=0, fn=0)
    for row, prediction in zip(rows, predictions):
        detected = prediction["dust"]
        label = int(row["label"])
        if label not in (0, 1):
            raise ValueError("Expected a binary label")
        counts[("t" if detected == bool(label) else "f") + ("p" if detected else "n")] += 1
        row.update(prediction)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data/prototype/clip_predictions.csv")
    args = parser.parse_args()
    model = DustBaseline()
    if args.manifest:
        evaluate(model, args.manifest, args.output)
        return
    print('{"ready":true}', flush=True)
    for line in sys.stdin:
        try:
            records = json.loads(line)
            predictions = model.score_pairs([(r["previous"], r["current"]) for r in records])
            print(json.dumps(predictions), flush=True)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(json.dumps({"error": str(exc)}), flush=True)


if __name__ == "__main__":
    main()
