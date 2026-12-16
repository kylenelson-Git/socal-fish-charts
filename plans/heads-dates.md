# Heads-up dates: download time vs observation time (Dec 16, 2026)

From an independent review of main (d3122b0a).

1. A last good copy's heads-up line gave only `from` (status `good`: when we downloaded it) as if it were the data's date. Live, the
   ACSPO and Sentinel-3 lines said "from Wed Dec 16, 12:19 AM" while both copies' newest observations were Dec 14. The line now
   names both: "the last good copy, from the <download time> download (newest observation <time>)". The observation time is the
   copy's own `last` (fetch.check's newest time step, carried into the report by settle()); when it isn't there, the line gives the
   download time alone and never guesses one. The chart's `asof` is unchanged (the oldest copy's download time).
2. A successful build skips the water color when any required Sentinel-3 file is missing (chl_ok false; daily.yml runs big_chl.py only
   with in/CHL_OK). heads.py could still say the color "is using the last good copy" (one satellite kept, another missing). On a
   successful build, missing required color now wins over the stale/unknown wording: "missing today". A failed build's lines are
   unchanged.
3. tools/test_outage.py's end-to-end fixture had no wind.json, so heads.py added the wind line and the exact one-line assertion failed.
   The fixture now has a fresh wind forecast; the assertion is unchanged.

Tests: tools/test_heads.py (new cases for 1 and 2), tools/test_outage.py (fixture).
