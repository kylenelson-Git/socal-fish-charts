# Pinned sample data, Dec 11, 2026

The test gate (`tools/run_gate.py`) serves these files in place of `web/data/`, and starts the test clock at
`clock_utc` in `MANIFEST.json`, so a gate run gives the same answer on any day, whatever the ocean is doing.

- **What:** every data file the app reads: the 12 committed to `web/data/` (`pipes.json` added on Dec 11 with v0.25.0 and replaced with v0.26.0's and v0.26.1's that evening, the same file as committed) and the 12 the daily build makes
  (now, currents, wind, bait, landings, kelp, curfc, baja, storms, status, history, accuracy).
  `grounds.json` was replaced on Dec 12 with the known grounds added (a new `known` list beside the same 20 grounds; the same file as committed), and again on Dec 13 with the Trip plan rules (Box Canyon for yellowfin as a rare exception, three weather buoys as known yellowfin grounds, a `how` per fish; the same file as committed), and on Dec 14 with the San Clemente Basin buoy offered from Dana Point Harbor too (Kyle, 7:39 AM: "Yes, when the trip reaches it"; the same file as committed), and on Dec 25 with Dana Cove off the halibut list (Kyle; the same file as committed).
  `mpa.json` and `spots.json` were replaced on Dec 23 with the protected areas' own rule lines and two corrected spot notes (words only: no shape or spot moved; the same files as committed).
  `usgs.json` and `spots.json` were replaced on Dec 24 with the depth fix: 807 close-up squares marked as built again, and two bank tops' depths corrected (no square, shape or spot moved; the same files as committed). On Dec 28 `usgs.json` was replaced again: the two squares west of the 43 marked as built once more. And again with the ship sonar at eight banks: the list of its tiles added, and the close-up squares it went into marked as built again (the same file as committed).
  `places.json` was replaced on Dec 22 with the 14 canyon names added (a new `canyons` list beside the same towns and piers; the same file as committed).
  `chart.json` was added on Dec 26 (tools/chart_file.py: the grid, coastline, depth lines and rough depths of `app.json`, which are the same every day; the same file as committed).
  `pastcur.json` was added on Dec 22 with the Currents button: past_currents.py run on NOAA's own radar maps for Dec 1 to 11, up to the same hour as `currents.json` (17:00 UTC). It is made by the build, not committed.
  `temp-loop/` was added on Dec 29 with the row of days: pipeline/temp_loop.py run on this folder's own `app.json`, `history.json` and `baja.json`, for Dec 11. Six days for the chart, one for Baja, no passes, as on the row's first day. It is made by the build, not committed.
  `tides.json` is left out on purpose: with no tide file the app asks NOAA, as the tests' stand-ins expect. tools/test_tide_book.py serves its own.
- **From:** the live site, copied in one go on Dec 11, 2026 at 21:41 UTC. Every file is from the 19:35 to 19:42 UTC build.
- **Size:** 8.1 MB. `history.json` stays whole, because the app always shows its six days.
- **Refresh:** only on purpose, in the same commit as a change to a data file's format, never automatically.
  Copy the files from the live site into a new `data-<date>/` folder, write its `MANIFEST.json` (hashes, build
  stamps, `clock_utc`), point `fixture` in `tools/suites.json` at it, and run the gate.
- **Credits:** the same as the live data's (see the README's "Data and credits").

The gate fails if a file here is missing, changed since it was pinned, not valid JSON, or not listed in `MANIFEST.json`.
