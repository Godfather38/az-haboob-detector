# Arizona highway dust camera collector

Install Python 3.12 and run these commands on Windows from the repository directory.

    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python collect.py

The process refreshes the public AZ511 camera directory every six hours and polls every enabled view on I-8, I-10 and I-17 every two minutes. Individual unavailable views are retried the next cycle. It saves RGB JPEGs at quality 80 with original aspect ratio and a maximum width of 640 pixels. It excludes exact copies of the AZ511 offline notice and the crossed-camera icon.

Frames use UTC retrieval time, which may differ from the time the camera captured the image. Files are stored in `data/YYYY-MM-DD/site-ID/view-ID/HHMMSSZ.jpg`. The URL, location, road and coordinates for each view are in `data/inventory.json`. Each cycle records saved, offline and failed counts in `data/collector.log`.

On the collection PC, Windows Task Scheduler starts **AZHaboobCollector** at user sign-in. The PC must be awake and its project drive mounted. Run `Get-ScheduledTaskInfo AZHaboobCollector` for the latest task status.
