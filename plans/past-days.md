# Past-day files, for "Fill in past catches"

Approved Dec 22, 2026 (the spec's section of that name). A catch logged late, or before the app saved conditions, gets the water temperature,
current, wind and waves measured at its place and time.

**Privacy.** The build makes one file per Pacific date for the whole area; the phone downloads the catch's date from the app's own site and works
out the reading itself. No request holds a place, and phones never ask NOAA.

**Measurements only.** No forecast, no ocean model. No record means empty.

| part | source (coastwatch.pfeg.noaa.gov) | from | in the file |
|---|---|---|---|
| `sst` | NASA MUR, `jplMURSST41`, that date's map (centered 09:00 UTC) | Jan 1, 2022 | every other cell (0.02°), 0.1 °F |
| `cur` | shore radar, `ucsdHfrW2` (2 km) and `ucsdHfrW6` (6 km), hourly, checked as `currents.py` checks it | about 91 days before launch, kept from then on | cm/s, cells that ever have a reading that day |
| `obs` | buoys and shore stations, `cwwcNDBCMet`, `now.py`'s limits | Jan 1, 2022 | the reading nearest each hour: wind, waves, water |

- `pipeline/past_days.py` (format at its top) writes `YYYY/YYYY-MM-DD.json.gz` and `index.json`. A date's hours run from 1 h before midnight to 1 h
  after the next, so 26, or 25 and 27 at the clock changes.
- A date is asked for from two days on. A part that isn't there yet is left out and named in `pend`; after 10 days it is settled as `null`.
- ERDDAP turns away a whole request that runs past its newest map, so that one is asked again up to `(last)`. A 404 without "no matching results"
  is an outage, never "no record".
- Requests: 4 a day (one a source, two radar maps), 12 a run at most, 3 s apart, none after a refusal. Filling in from 2022 is under 200, once.
- Size: about 17 KB a date without radar, 134 KB with: about 30 MB at first, then 45 MB a year (Pages allows 1 GB; the site is about 130 MB).
- MUR against nine buoys through 2025 (20,926 daytime readings): typical miss 0.8 °F, within 2 °F 92% of the time. MUR may use those buoys, so this
  isn't independent. The app shows it as "about", whole degrees.
- Test: `tools/test_past_days.py` (made-up server, no network; about 15 s).
