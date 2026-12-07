# Two-frame dust prototype

Download the [prototype checkpoint](https://github.com/Godfather38/az-haboob-detector/releases/tag/student-v0.1.0) before starting inference. The release includes a SHA-256 checksum.

```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install Pillow numpy
gh release download student-v0.1.0 --pattern efficientnet-b0-dust.pt --dir data/prototype
python score_cameras.py --since 2026-12-07T05:55:00+00:00
```

Replace the cutoff with the earliest current-frame capture to score. The command uses the latest observation per view and the closest available prior observation within 540–660 seconds. It loads and warms the checkpoint before scoring. Results in `data/prototype/camera-inference.csv` include the actual capture gap, unchanged-file indicator, score and flag. A score of 0.5 triggers a flag. Camera images use collector UTC time. Some stations serve the same image more than once.

## Training and evaluation

EfficientNet-B0 takes six channels in current-RGB, previous-RGB order at 224×160. Fine-tuning updated the input convolution, final convolution block and binary classifier for four epochs on 106 examples. Positive examples came from three Arizona dust videos. Codex visually inspected the clips and both images of each clear-road pair. Video times refer to playback; the relationship to real-world time is unknown. These labels are visual review labels.

The fixed 19-example test set holds out the entire August 8, 2025 storm video (five pairs) and ten separate nighttime AZ511 sites (575–587-second capture gaps). Four additional daytime road photos serve as static clear-sky controls. The five positive pairs show one storm. The training videos and nighttime camera negatives differ in lighting, viewpoint and source. These results cannot estimate storm-day detection or false alarms per camera-day.

| Same holdout at the fixed operating point | Dust pairs detected | Nighttime AZ511 false flags | Daylight road false flags |
|---|---:|---:|---:|
| Two-frame EfficientNet-B0 | 5/5 | 0/10 | 1/4 |
| Zero-shot CLIP baseline | 5/5 | 0/10 | 1/4 |

Both scored 18/19. EfficientNet flagged the clear I-40 photo at 0.966; CLIP flagged a different daytime photo. Warmed student inference on predecoded inputs ran at 45.6 pairs/second on the local RTX 5070 Ti. This excludes image reading. [Baseline details](BASELINE.md)

A separate overnight capture produced 192 paired views, with observed capture gaps of 563–600 seconds. The warmed student scored the full pass in 2.67 seconds including image I/O. Fifteen earlier/current files were identical. Four alerts fired. Visual inspection found headlight glare or low-light infrared imagery in three and a crossed-out camera icon in one. No alert showed a visible dust wall. This was one collection cycle.

See `student-manifest.csv` for source IDs, splits, labels and times. Training requires the listed files under `data/`. To reproduce the fit on those local inputs:

```powershell
python student.py --manifest student-manifest.csv
```

For a fresh capture collection, `python prepare_pairs.py` produces numbered before/after contact sheets. Save the indices of confidently clear pairs, one per line, then run `python prepare_pairs.py --accepted <file>`. This creates a new manifest with fixed event- and site-disjoint splits.

## Sources and licensing

The prototype modifies Ross Wightman's ImageNet-pretrained EfficientNet-B0 weights ported by Torchvision. The release applies Apache 2.0 to the checkpoint. The original EfficientNet architecture is by Mingxing Tan and Quoc V. Le. [Original weights](https://huggingface.co/timm/efficientnet_b0.ra_in1k) · [Torchvision model](https://docs.pytorch.org/vision/main/models/generated/torchvision.models.efficientnet_b0.html) · [Checkpoint license](STUDENT-LICENSE.txt)

AZ511/Arizona Department of Transportation supplied the interstate camera snapshots. The release contains weights and collection code. Original media retain their source licenses. [Arizona 511 cameras](https://az511.gov/list/Cameras)

| Video | Creator | License |
|---|---|---|
| [July 5, 2011 dust storm](https://commons.wikimedia.org/wiki/File:Dust_Storm_on_7-5-2011.webm) | TheOkjoe | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| [June 26, 2012 Phoenix dust storm](https://commons.wikimedia.org/wiki/File:Phoenix_Dust_Storm_-_June_26,_2012.webm) | Brock Whittaker | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| [Phoenix DustStorm, August 11, 2012](https://commons.wikimedia.org/wiki/File:Phoenix_DustStorm.webm) | epicrender | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| [North Phoenix, August 8, 2025](https://commons.wikimedia.org/wiki/File:North_Phoenix_Dust_Storm_08-08-2025_-_Wikimedia(1).webm) | Stu in Flag | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |

Daylight controls used [I-8 Eastern Terminus](https://commons.wikimedia.org/?curid=1831294) by Patriarca12 (CC BY-SA 2.5), [I-17 southern terminus](https://commons.wikimedia.org/?curid=10873679) by Patriarca12 (CC BY-SA 3.0), [I-40 westbound](https://commons.wikimedia.org/?curid=70178526) by Ken Lund (CC BY-SA 2.0) and [I-10](https://commons.wikimedia.org/?curid=150609359) by the Federal Highway Administration (public domain).
