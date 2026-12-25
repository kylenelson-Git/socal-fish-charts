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
- A date is asked for two days on and once more five days on (late readings; NASA's finished map in place of its first one). A second look adds and
  improves; it takes a reading away only when NOAA has withdrawn it or the checks throw it out. Radar still missing or thin is looked at again every 15 days
  while its server has the day. What may still change is named in `pend`.
- `null` means there is no record we can get. Temperature and buoys: the server answered properly on two different days, 10 days on or later, holds later
  dates, and has nothing for that one (or answered on five days with something unusable). Radar: its server has dropped the day. An outage, a late post or
  a broken map is never `null`.
- A request that fails is asked for in halves next time, after everything else, so one bad date can't hold up the rest.
- Buoy readings are asked for with 6 hours on both sides, so a date's first and last hours are checked like the others. Station names are shortened as on the live map.
- ERDDAP turns away a whole request that starts before its oldest map or ends after its newest, so the part it does have is asked for again. A 404
  without "no matching results" is an outage.
- Requests: 4 a day (one a source; each covers the last few dates), 12 a run at most, 3 s apart. A dataset that fails is skipped for the run; after a
  403, 429, 503 or three failures nothing more is asked. Radar days about to expire come first. Filling in from 2022 is under 200, once.
- A run goes red (GitHub emails it) when one kind has had no new date for over 7 days or a file is damaged; `tools/audit_live.py`, run daily by
  `accuracy.yml`, checks the published list from outside in case the job itself stops.
- **Switched off since Dec 24, 2026** (the "Past-day files" workflow is disabled on GitHub): coastwatch.pfeg.noaa.gov's robots.txt asks programs not to make
  the requests it needs. Saved dates stay on the site and keep filling in catches. Switch it on again only with NOAA's yes or an allowed source: GitHub, Actions,
  "Past-day files", "Enable workflow". `tools/audit_live.py` reports the pause and goes back to its 9-day limit once a newer date is on the site. The Log book
  says a reading "may" fill in. Radar days older than about 91 days can't be fetched later.
- Size: about 25 KB a date without radar, 140 KB with: about 56 MB at first, then 50 MB a year (Pages allows 1 GB; the site is about 130 MB).
- MUR against nine buoys through 2025 (20,926 daytime readings): typical miss 0.8 °F, within 2 °F 92% of the time. MUR may use those buoys, so this
  isn't independent. The app shows it as "about", whole degrees.
- Test: `tools/test_past_days.py` (made-up server, no network; about 3 minutes; `SFC_PARTS=1` runs one part).
- A station's position is the one NOAA lists now, also for old readings: a buoy that has been moved shows its present place.

## In the app (`web/app.js` pastFill, `web/logpage.js`; switch `CFG.pages.logPast`)

- Opening the Log book fills what is missing (water temperature, current, wind, waves) for catches with a place, at least two days old: newest date
  first, one file at a time, at most 40 dates a visit. No signal, a missing, cut-off or wrong file: the catch stays as it was and the next visit tries again.
- Water: the map's nearest cell, or the nearest water within two cells with no land between; whole degrees, "about". A place on the drawn shore (a dock, a beach, a pier) uses the drawn water in front of it, at most 0.3 nm away, and a map cell at most 1.8 nm away, never one on the other side; in San Diego Bay only the bay's own cells count. No radar current is given on the shore. Mission Bay stays blank (the map has no cells there), and so does a harbor or lagoon the map doesn't draw, unless it is within 0.3 nm of drawn water, where it gets that water's reading like the beach beside it. The nearest buoy's reading goes beside it.
- Current: the average of the radar hours around the catch (at least two of three), the 2 km map first, then the 6 km one, else the nearest reading within 4 km
  over water, as on the live map. Never inside a bay.
- Wind and waves: the nearest station within 35 nm that has a reading within the hour.
- A saved reading is never replaced. `cond.filled[k] = {...}` says where a filled one came from (`true` still means worked out from the time and place);
  `cond.past[k]` says why one is missing, and `cond.past.look` is the day it was last looked for when more may still come (again daily for 12 days, then weekly).
- Moving a catch, or changing its time, drops what was filled for the old place; the next visit fills the new one. Its first live readings are still kept aside.
- Test: `tools/test_past_catches.py`.
- Known and left: the past-days branch's history grows by about 190 MB a year (each day rewrites the few newest files); every job fetches it at depth 1, so only a full clone feels it. Look again before it passes 1 GB. Newport Harbor and Marina del Rey, which the map never reads, say "Not posted yet" until that date's map is up, then "No satellite reading there".
