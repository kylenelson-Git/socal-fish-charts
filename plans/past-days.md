# Past-day files, for "Fill in past catches"

Approved Dec 22, 2026 (the spec's section of that name). A catch logged late, or before the app saved conditions, gets the water temperature,
current, wind and waves measured at its place and time.

**Privacy.** The build makes one file per Pacific date for the whole area; the phone downloads the catch's date from the app's own site and works
out the reading itself. No request holds a place, and phones never ask NOAA.

**Measurements only.** No forecast, no ocean model. No record means empty.

| part | source (coastwatch.pfeg.noaa.gov) | from | in the file |
|---|---|---|---|
| `sst` | NASA MUR, `jplMURSST41`, that date's map (centered 09:00 UTC) | Jan 1, 2022 | every other cell (0.02°), 0.1 °F |
| `cur2`, `cur6` | shore radar, `ucsdHfrW2` (2 km) and `ucsdHfrW6` (6 km), hourly, checked as `currents.py` checks it | about 91 days before launch, kept from then on | cm/s, cells that ever have a reading that day |
| `obs` | buoys and shore stations, `cwwcNDBCMet`, `now.py`'s checks and its three left-out harbor stations | Jan 1, 2022 | the reading nearest each hour: wind, waves, water |

- `pipeline/past_days.py` (format at its top) writes `YYYY/YYYY-MM-DD.json.gz` and `index.json`. A date's hours run from 1 h before midnight to 1 h
  after the next, so 26, or 25 and 27 at the clock changes.
- A date is asked for two days on and once more five days on (late readings; NASA's finished map in place of its first one). The second look only
  adds or improves. What may still change is named in `pend`.
- `null` means there is no record we can get: the server answered properly, holds later dates, and has nothing for that one 10 days on (or has
  answered five times with something unusable), or the radar's server has dropped the day. An outage, a late post or a broken map is never `null`.
- ERDDAP turns away a whole request that starts before its oldest map or ends after its newest, so the part it does have is asked for again. A 404
  without "no matching results" is an outage.
- Requests: 4 a day (one a source; each covers the last few dates), 12 a run at most, 3 s apart. A dataset that fails is skipped for the run; after a
  403, 429, 503 or three failures nothing more is asked. Radar days about to expire come first. Filling in from 2022 is under 200, once.
- A run goes red (GitHub emails it) when one kind has had no new date for over 7 days or a file is damaged; `tools/audit_live.py`, run daily by
  `accuracy.yml`, checks the published list from outside in case the job itself stops.
- Size: about 17 KB a date without radar, 140 KB with: about 30 MB at first, then 50 MB a year (Pages allows 1 GB; the site is about 130 MB).
- MUR against nine buoys through 2025 (20,926 daytime readings): typical miss 0.8 °F, within 2 °F 92% of the time. MUR may use those buoys, so this
  isn't independent. The app shows it as "about", whole degrees.
- Test: `tools/test_past_days.py` (made-up server, no network; about a minute).
- A station's position is the one NOAA lists now, also for old readings: a buoy that has been moved shows its present place.
