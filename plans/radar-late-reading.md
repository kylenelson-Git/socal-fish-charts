# A failed radar read no longer leaves an old map up (Dec 26, 2026)

**What a person saw.** Dec 25, 10:29 PM Pacific: the offshore currents (the 6 km radar) said 2 PM, while the forecast in the same build
already had that radar to 7 PM.

**Why.** Two scripts read the same radar in every build. `currents.py` (the readings on the map) asks NOAA's buoy center for 25 hours as
text; `forecast_currents.py`, minutes later, asks only for the newest hours, in a compact form, and keeps them in its record
(`pipeline/in/hfr_*.npz`). On a slow evening the big read timed out in build after build while the small one got through. One failure in
the 2 km read also skips the 6 km read. The map then kept the live grid ("reused"), however old, though the newer hours were on this machine.

**The requirement**
1. After the forecast step, a radar grid in `currents.json` marked `reused`, or missing, is rebuilt from the record when the record's
   newest covered hour is later than the grid's own (`past_currents.freshen()`).
2. The same sums and checks as a download: `currents.grid()` on the last 25 hours of the record, so "now", "day", the quality checks and
   the times mean what they always did. The grid isn't marked reused, and check.py judges it as a fresh one.
   Every one of those hours needs its full reading (`map_uv`). The forecast's own record keeps whole cm/s, and an hour known only that
   way can pass a speed check its real reading fails, so with any such hour the grid stays as it is. After an update from an older
   record that means about the first 20 hours; a record read whole has them all at once.
3. No request to NOAA.
4. Never: over a grid read fresh this run (its newest hour may be earlier because quality control took one back); with a "now"
   average that holds an hour the forecast step didn't read itself this run, for the same reason (the record says which hours it read, and
   when; the "day" average also uses the record's older hours); with an equal or older
   hour; with an hour over 10 hours old (check.py refuses a fresh grid past 12, and runs later) or ahead of the clock; with a grid
   check.py would refuse, or one that makes the whole file fail; or in any way that touches the model grids or the other radar grid.
5. A record that can't be read, or anything else that goes wrong, leaves `currents.json` exactly as it was, and the past days are still made.
6. The buoys-only build carries the live file and doesn't run this.

**Tests.** `tools/test_past_currents.py` ("late") and `tools/test_pipeline_fixes.py` (10n).

**Not changed.** With no `currents.json` at all (both reads and the live copy failed) none is made up. Also as before: how often the builds run, how late NOAA posts an hour (about 2 hours), and the app's 6-hour limit on a reading.
