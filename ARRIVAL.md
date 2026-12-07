# Dust arrival estimates

Supply the first dust onset at two different AZ511 camera **sites** on the same highway. Use timezone-aware timestamps. The inventory is produced by collect.py. Download Arizona place centroids once with PowerShell.

    Invoke-WebRequest https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_gaz_place_04.txt -OutFile data/az_places.txt
    python arrival.py FIRST_SITE FIRST_ONSET SECOND_SITE SECOND_ONSET

The tool divides straight-line site separation by elapsed time, assumes the same front continues in that direction at constant speed, then projects arrival times for downstream sites and town centroids. Defaults are a 10 km lateral corridor and a 60 minute horizon. Two cameras measure apparent motion along one baseline. A front crossing obliquely or two unrelated dust flags can produce a misleading estimate. Retrieval cadence also limits timing precision. This prototype has no measured arrival-time accuracy.
