# NOAA-21's water color from NOAA's archive on Amazon, and NOAA-21 alone (Dec 23, 2026)

Requirement: the spec's "Fresher water color from NOAA's Amazon copy". Kyle approved the NOAA-21-alone map as pictured, Dec 22, 2026.

Why: CoastWatch's NOAA-21 (and NOAA-20) water color has had no day newer than Dec 10, and its Sentinel-3 files fail on and off since Dec 18.

- `pipeline/n21_aws.py`: one listing a build, each new file read once by HTTP range (about 10 to 16 MB a day), one map a day on ERDDAP's lattice.
- `fetch.py` `color_from_amazon()`: the newest of Amazon's map, ERDDAP's and the last good copy (under 72 h), whole, never mixed. After 72 h without Amazon, ERDDAP's older map is the gap fill again, as before this change.
- NOAA-21 alone: `in/CHL_OK` says "NOAA-21" when a Sentinel-3 file has no copy under 72 h and NOAA-21's newest pass that saw at least 15% of the water is under 120 h old. big_chl.py
  then uses its usual match to Sentinel-3 (-0.174 in log10), marks every day estimated, and the app's note, credit and heads-up say so.

Measured Dec 22, 2026: on Dec 9 and 10 (the days both have) the two copies see the same spots within 1%, Amazon reading 9% and 5% higher in the middle.
Against the live map's Sentinel-3 days Dec 18 and 19 (88,207 spots) Amazon's match was -0.155 and -0.170, beside the usual -0.174. Builds of Dec 12, 14
and 21 measured -0.193, -0.164 and -0.150 on ERDDAP's copy.

Undo: repository variable SFC_N21_AWS = 0.
