# Arizona highway dust detector

The prototype scores two camera frames roughly ten minutes apart. It uses a six-channel EfficientNet-B0 and can keep the model loaded across camera batches. Get the trained weights from the [student release](https://github.com/Godfather38/az-haboob-detector/releases/tag/student-v0.1.0). Setup and inference commands are in [STUDENT.md](STUDENT.md).

The student and zero-shot CLIP baseline both scored 18/19 on a small source-separated test. All five positive examples came from one video. Each model misclassified one of four clear daytime road controls. The student then processed 192 camera pairs in 2.67 seconds. Visual review found three low-light false alerts and an offline-camera icon, which the collector now filters. Storm-day detection rate and daily false-alarm frequency remain unmeasured.

* [Camera acquisition](COLLECTOR.md) covers I-8, I-10 and I-17. Running it continuously accumulates frames until stopped.
* [Student](STUDENT.md) and [CLIP baseline](BASELINE.md) report the fixed comparison.
* [Arrival estimator](ARRIVAL.md) projects onsets recorded at two sites onto downstream camera locations and towns.
* collect_videos.py gathers openly licensed Arizona dust-storm footage with attribution. tag_events.py links NOAA Storm Events to candidate camera review windows.
