# Past-day files, for "Fill in past catches"

Approved Dec 22, 2026 (the spec's section of that name). A catch logged late, or before the app saved conditions, gets the water temperature,
current, wind and waves measured at its place and time.

**Privacy.** The build makes one file per Pacific date for the whole area; the phone downloads the catch's date from the app's own site and works
out the reading itself. No request holds a place, and phones never ask NOAA.

**Measurements only.** No forecast, no ocean model. No record means empty.

**No request of its own (Dec 26, 2026).** `past.yml` makes the files from what the hourly build has already downloaded and keeps between runs in the Actions
cache; it restores that cache and never saves to it. The first source, coastwatch.pfeg.noaa.gov, bars programs from these requests in its robots.txt, so the job
was off from Dec 24 until this change. That way stays behind `past_days.py --server`, for older dates should NOAA allow it; no workflow uses it.

| copy | holds | so a stop shows (a red run) |
|---|---|---|
| `pipeline/in/m_mur.csv` (NASA MUR, from NASA first) | 6 days | after 4 days without a new date; a longer stop leaves dates without a temperature |
| `pipeline/buoys/store.json.gz` (NOAA's buoy center) | 9 days | after 5 |
| `pipeline/in/hfr_ucsdHfrW2.npz`, `hfr_ucsdHfrW6.npz` (radar, NOAA's buoy center) | 48 days | after 7 |

- A copy that is missing, damaged, on another grid or in other units is not used: that part stays "still to come" and the run says so. From the copies nothing is ever
  settled as "no record", except radar over 89 days old. A date is only made where the copy holds it from its first hour.
- A look counts as of the day the copy was made, not the day it is read: a copy that has stopped never finishes a date, and an older copy (the last good one)
  never goes over a newer one. A buoy whose own file failed keeps the date open for up to 7 days.
- One date missing between others turns the run red too, on days 4 to 6 (temperature) and 5 to 7 (buoys). A damaged file is made again only when the copies
  still give every part of its date in full; else it is reported and left.
- The radar record is not corrected after its hours are read (the build asks again for the last 5 hours only), so after a full first look the second
  one only fills in empty hours. Dates from the first source keep that source's readings.
- A date whose finished temperature map the copy let go before it was looked at keeps its first map and stays in `pend` (Dec 20, 2026). So do the buoys of Mar 11 to
  Apr 10, 2023, which the copies never reach.
- The temperature map is the live chart's box (30.3 to 34.5 N, 120.6 to 115.8 W); dates to Dec 22, 2026 reach a little farther south and east,
  and there a finished map goes over the part it covers. The Harvest buoy
  (46218), just outside the live app's box, isn't in later dates.
- Rehearsed on the real copies on Dec 26, 2026, beside days made the old way: radar the same to the cm/s for finished days, temperatures equal on Dec 19 and
  within 0.1 °F on Dec 20, the same 35 stations.
- A wave reading with its period goes before a nearer one without; a second look at the same reading never drops its period; a station without a name goes by its number.
- 6 km radar: Sep 24 to Dec 21, 2026 from a copy kept that week, then daily. **Added by hand before the job's first run**: the job
  settles radar that is missing and over 89 days old as "no record".
- Switching on (once): add those files to the `past-days` branch, with the days from Dec 19, 2026 that a rehearsal on GitHub made on Dec 27 (each day the first run waits after
  that, the temperature copy lets one go: the finished maps of Dec 21 and 22, then all of Dec 23, and nothing reports it). Then GitHub, Actions, "Past-day files", Enable
  workflow, Run workflow. Merging alone doesn't start it.

| part | first source (`--server`: coastwatch.pfeg.noaa.gov) | from | in the file |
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
- Requests, with `--server` only: 4 a day (one a source; each covers the last few dates), 12 a run at most, 3 s apart. A dataset that fails is skipped for the run; after a
  403, 429, 503 or three failures nothing more is asked. Radar days about to expire come first. Filling in from 2022 is under 200, once.
- A run goes red (GitHub emails it) when one kind has had no new date for some days (the table above) or a file is damaged; `tools/audit_live.py`, run daily by
  `accuracy.yml`, checks the published list from outside in case the job itself stops.
- `tools/audit_live.py` allowed for the pause of Dec 24, 2026 and goes back to its limits once a newer date is on the site: 5 days for the temperature, 6
  for the buoys and 9 for the radar, so a job that stops by itself is said while the copies still hold what it missed.
- Size: about 25 KB a date without radar, 140 KB with: about 56 MB at first, then 50 MB a year (Pages allows 1 GB; the site is about 130 MB).
- MUR against nine buoys through 2025 (20,926 daytime readings): typical miss 0.8 °F, within 2 °F 92% of the time. MUR may use those buoys, so this
  isn't independent. The app shows it as "about", whole degrees.
- Test: `tools/test_past_days.py` (made-up server and copies, no network; about 4 minutes; `SFC_PARTS=90` runs only parts 9 and 10, the copies).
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
