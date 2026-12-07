"""Train and load the EfficientNet-B0 two-frame dust prototype."""
import argparse
import csv
import json
import os
import random
import time
from pathlib import Path

import torch
from PIL import Image
from torch import nn
from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0
from torchvision.transforms.functional import pil_to_tensor

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "data/prototype"
HEIGHT, WIDTH = 160, 224


def make_net(pretrained=False):
    model = efficientnet_b0(weights=EfficientNet_B0_Weights.DEFAULT if pretrained else None)
    model.requires_grad_(False)
    stem = model.features[0][0]
    stacked = nn.Conv2d(6, stem.out_channels, stem.kernel_size, stem.stride,
                        stem.padding, bias=False)
    with torch.no_grad():
        stacked.weight.copy_(stem.weight.repeat(1, 2, 1, 1) / 2)
    model.features[0][0] = stacked
    model.features[-1].requires_grad_(True)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 1)
    return model


def pair_tensor(previous, current):
    frames = []
    for path in (current, previous):
        with Image.open(path) as original:
            rgb = original.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
            frames.append(pil_to_tensor(rgb))
    return torch.cat(frames)


def normalized(batch):
    mean = batch.new_tensor([0.485, 0.456, 0.406]*2)
    std = batch.new_tensor([0.229, 0.224, 0.225]*2)
    return (batch - mean[None, :, None, None])/std[None, :, None, None]


def load_student(checkpoint, device="cuda"):
    """Load once at startup; pass batches to predict() for continuous inference."""
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    model = make_net()
    model.load_state_dict(state["state_dict"])
    return model.to(device).eval()


@torch.inference_mode()
def predict(model, inputs):
    device = next(model.parameters()).device
    batch = normalized(inputs.to(device).float()/255)
    return model(batch).flatten().sigmoid()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=WORK/"pairs.csv")
    parser.add_argument("--output", type=Path, default=WORK)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("TORCH_HOME", str(ROOT/"data/models"))
    seed = 4701
    random.seed(seed)
    torch.manual_seed(seed)
    device = torch.device("cuda")
    with args.manifest.open() as src:
        rows = list(csv.DictReader(src))
    image = torch.stack([pair_tensor(ROOT/r["previous"], ROOT/r["current"]) for r in rows])
    label = torch.tensor([float(r["label"]) for r in rows], device=device)
    train = torch.tensor([i for i, r in enumerate(rows) if r["split"] == "train"])
    test = [i for i, r in enumerate(rows) if r["split"] == "test"]
    if set(label[train].tolist()) != {0., 1.} or set(label[test].tolist()) != {0., 1.}:
        raise ValueError("Both classes required in both splits")
    for column in ("site", "event_group"):
        training = {rows[i][column] for i in train.tolist()} - {""}
        if any(rows[i][column] in training for i in test):
            raise ValueError(f"Leakage across {column}")
    model = make_net(pretrained=True).to(device)
    # Fix pretrained running statistics on the small training set. The new stem,
    # final convolution and binary head receive gradients.
    model.eval()
    model.classifier.train()
    optimizer = torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),
                                  lr=0.0004, weight_decay=0.01)
    pos_weight = (1-label[train]).sum() / label[train].sum()
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    scorer = torch.amp.GradScaler("cuda")
    for epoch in range(4):
        for idx in train[torch.randperm(len(train))].split(12):
            batch = image[idx].to(device).float()/255
            # Flip both times together; share the brightness gain for each pair.
            if random.random() < 0.5:
                batch = batch.flip(-1)
            gain = torch.empty((len(idx), 1, 1, 1), device=device).uniform_(0.6, 1.3)
            batch = normalized((batch*gain).clamp(0, 1))
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.float16):
                loss = loss_fn(model(batch).flatten(), label[idx])
            scorer.scale(loss).backward()
            scorer.step(optimizer)
            scorer.update()
        print(f"Epoch {epoch+1}/4 complete", flush=True)
    checkpoint = args.output/"efficientnet-b0-dust.pt"
    torch.save({"state_dict": model.state_dict(), "input_order": "current,previous",
                "height": HEIGHT, "width": WIDTH, "threshold": 0.5}, checkpoint)
    model = load_student(checkpoint)
    with torch.inference_mode():
        predict(model, image[test[:1]])  # Warm before timing inference.
        torch.cuda.synchronize()
        start = time.perf_counter()
        probs = torch.cat([predict(model, image[idx]) for idx in
                           (test[i:i+16] for i in range(0, len(test), 16))]).cpu().tolist()
        elapsed = time.perf_counter()-start
    output = []
    for i, score in zip(test, probs):
        output.append({**rows[i], "probability": score, "prediction": int(score >= 0.5)})
    with (args.output/"predictions.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=output[0].keys())
        writer.writeheader()
        writer.writerows(output)
    tp = sum(r["label"] == "1" and r["prediction"] == 1 for r in output)
    fp = sum(r["label"] == "0" and r["prediction"] == 1 for r in output)
    report = dict(train=len(train), test=len(test), threshold=0.5, true_positive=tp,
                  positive=sum(r["label"] == "1" for r in output), false_positive=fp,
                  negative=sum(r["label"] == "0" for r in output),
                  warm_gpu_pairs_per_second=len(test)/elapsed, hardware=torch.cuda.get_device_name(0))
    (args.output/"student-metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
