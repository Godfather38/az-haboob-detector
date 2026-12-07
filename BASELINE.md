# Zero-shot dust baseline

The baseline uses the public [OpenAI CLIP ViT-B/32](https://github.com/openai/CLIP) checkpoint. It compares each frame with fixed descriptions of dust and confounders. A frame flags when its best-matching dust description outscores every clear, night, glare and rain/fog description. The reported 0–1 score expresses relative prompt similarity. It has no probability calibration.

## Run

From the project directory, use a local Python 3.12 environment and the CUDA 12.8 build.

    python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
    python -m pip install "setuptools==78.1.0" "wheel<0.46"
    python -m pip install --no-build-isolation -r requirements-baseline.txt
    python dust_baseline.py

Start the process before accepting requests. It verifies or downloads the 338 MiB checkpoint into `data/models/clip`, loads weights on the GPU, encodes the text descriptions and runs a warm-up image. Wait for `{"ready":true}`. Then send one JSON array per line to stdin with one object per camera view, for example

    [{"previous":"path/to/earlier.jpg","current":"path/to/current.jpg"}]

Each input pair returns one object with `previous_score`, current `score`, and current `dust`. Inputs should be ordered by retrieval time and belong to the same view. Both frames are scored independently. The baseline uses only the current score for classification. Use one long-lived process or keep one `DustBaseline()` instance and call `score_pairs(pairs)` for each cycle. Paths in the interactive interface are relative to the process working directory.

## Evaluate

    python daylight_controls.py
    python dust_baseline.py --manifest data/prototype/pairs.csv

Evaluation reads exactly the rows marked `test`. Paths in the manifest are relative to the repository. Predictions and the input row metadata are written to `data/prototype/clip_predictions.csv`. The four Commons controls are static daytime road photos. The acquisition script retains artist attribution, source URLs, licenses and checksums beside the downloaded images.

On the December 2026 prototype holdout, CLIP flagged 5/5 dust frames from one Arizona storm video, 0/10 clear nighttime AZ511 views and 1/4 clear daytime roadway photographs. The false flag was the I-8 eastern terminus photo. The test contained 19 labeled pairs. A full labeled camera-day is needed to measure false alarms per camera per day. A warmed pass over 192 recorded camera pairs, including local image reads, took 67.8 seconds on an RTX 5070 Ti. One pair contained the crossed-camera placeholder that the collector now excludes.
