# Pipeline fixes from the Dec 15 data review, branch fixes-pipeline

Source: the lead's list (findings 3, 4, 5, 6, 8, 9). Each was read in the code before fixing. Rules: no network to data sources,
no pipeline runs that fetch, no browser tests here (the lead runs those).

## Tests first
- tools/test_pipeline_fixes.py (NEW: needs a line in tools/suites.json, "gate" list, which this branch may not touch; run_gate fails
  until it's listed). Plain Python on made-up inputs; the app's unpack() is run in node, outside any page.
- tools/test_wind_waves.py (gate): section 4, fog and thunder reach (finding 8).
- Before the fixes: test_pipeline_fixes 5 passed, 17 failed; test_wind_waves 20 passed, 2 failed (the new checks).
- Python here: numpy, pandas and scipy aren't installed on this PC; the tests ran in a throwaway venv in the session scratchpad.

## Findings, rules and tests
### 3. forecast_currents.py: the outer waters' score borrowed mid's (real)
- Read: the windless outer score was computed inside the buoy-wind/NWS try, after buoy_wind() and nws_wind(); either throwing
  left `scores.setdefault("outer", scores["mid"])`. With under 30 outer cells, `scores["outer"] = scores["mid"]` too. The app's
  fcSure() also fell back to mid whenever the zone's score was falsy.
- Rule: the windless outer score is computed first, radar only, for the 6 km grid. The wind step only decides whether the wind
  variant replaces it. If it can't be computed (under 30 outer cells, or no lead with 200 checks), score.outer is published as
  null. fcSure() (web/app.js) shows no score for a zone marked null; a file without the key at all still falls back to mid (old files).
- Tests: test_pipeline_fixes "3 outer score: ..." (main() on a made-up record with the buoy wind step failing; too few outer cells)
  and "3 app: fcSure() ...".
### 4. Day maps and history.json pinned at 55 °F (real)
- Read: big_export.py packed cube and scube with T() (t8: 55 to 80.4 °F, 0.1 steps), and make_app_data.py's fill() wrote history.json's
  days as "t8:". Only the best-guess map had the wider t15 (50 to 88.1 °F). t15 doesn't reach 45 °F, so it wasn't reused.
- Rule: a new scale, t16: 45 °F + 0.16 °F steps (45.0 to 85.6 °F), 255 = blank, worst rounding 0.08 °F. cube and scube use it;
  fill() keeps whatever label its inputs carry (and refuses a mix); history.json is now {"v": 2, "scale": "t16", ...}.
  The app reads by each string's own label, so an old cached history.json (t8) still reads right.
- App: web/app.js unpack() (the packed-grid reader) gains `t16 -> 4500 + 16 v` (hundredths of °F). Nothing else changes:
  setDay() reads history days through unpack().
- Not changed: app.json's "temp" (t8, kept for apps from before Dec 7) and "temp15"; site/data.json's "temp" and "fused".
- Risk to note: an app shell from before this change would read a t16 history day as the chlorophyll scale (garbage on the
  6-day slider) until it updates. Release with the usual shell bump.
- tools/test_blend_fallback.py 4a compared the reference scripts' history days byte for byte; it now reads both to °F
  (hist_alike: same blanks, within half a step of each scale). Not run here (it runs the whole map build).
- Tests: test_pipeline_fixes "4 ..." (T16 round trip at 50 and 82 °F, fill(), history header, app unpack() in node for t16/t15/t8).
### 5. model_currents.py: the model scored against a stale radar "now" (real)
- Read: with the 6 km grid reused, g6 was None, so the model was taken at the current hour (su = nu) and scored against every radar
  grid, reused ones included, whose "now" was hours or a day old. That agreeNow was published and could trigger the swap to the
  24-hour mean. Also: with the radar more than 6 h old and the model lacking the radar's hours, su silently stayed the current hour.
- Rule (new qc()): reused grids aren't scored at all (now or day). "now" is scored only against fresh grids whose nowEnd is the
  fresh 6 km grid's newest hour, with the model at those same hours; otherwise agreeNow/modelNow/agreeAll are null with n 0, and
  the swap to the 24-hour mean can't happen. The app already treats a null agreeNow (nNow < 30) as no score.
- Not changed: "day" still compares the model's last 24 h to end with the radar's own 25-hour window (they differ when the radar
  is over 6 h old); not in the finding.
- Tests: test_pipeline_fixes "5 ..." (qc() on made-up grids: reused, fresh, model lacking the hour, the 24-hour mean still winning).
