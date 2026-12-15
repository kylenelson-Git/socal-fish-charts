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
### 6. currents.py: "now" across a gap; "day" on too few hours (real)
- Read: `newest = has[-3:]`, the last three hours with coverage, could straddle a gap (or an hour missing from the data entirely,
  which the time index doesn't even show) and was stamped nowHours 3. "day" needed max(8, half) of the covered hours, so a cell seen
  only through the first 13 hours of 25 (mostly one stage of the tide) passed its tide off as drift.
- Rule, now: the newest contiguous run of covered hours by the clock, up to 3. nowStart (new), nowEnd and nowHours say which hours;
  with one hour, one reading per cell is enough. Rule, day: a cell needs ceil(2/3) of the covered hours (17 of 25) and at least one
  in every quarter of the window. A quarter of 25 h is about half a 12.4 h tide, so no flood or ebb goes unseen; 2/3 keeps the
  leftover tide small (worst case, a missing third leaves about a quarter of the twice-daily tide's amplitude in the mean; a cell
  seen through only half the day could keep up to about 64% of the once-daily tide's, K1/O1, which is strong here). If the radar itself is out for a whole quarter, the day layer is blank for that run rather than biased.
- Effect to expect: somewhat fewer cells in the day layer at the edges of coverage (the fixture has ~1180 / ~890; pipeline/check.py
  doesn't gate radar cellsDay). Not measured here: the fixture has no hourly radar.
- Tests: test_pipeline_fixes "6 now: ..." and "6 day: ..." (grid() on made-up hourly maps). After the tests-first commit the
  first-quarter case was moved from hours 6-24 to 7-24: hour 6 is in the first quarter of a 25-hour window. It still fails before the fix.
### 8. wind.py: fog and thunder read as none 4-5 h into a 6-hour block (real)
- Read: parse() keeps only each weather block's start (NDFD lists start-valid-time for weather; 3-hourly to 72 h, then 6-hourly).
  The frames are HOURS = every 3 h to 72 h, then every 6 h, counted from the run's own hour (t0 = now, to the hour), so past 72 h a
  frame can sit 1-5 h into a block depending on when the run starts (the Dec 11 fixture's frames sit 1 h in; a run at 22Z sits 4 h in).
  x_at() looked back at most 3 h, so frames 4-5 h into a block got no value (no fog, no thunder).
- Rule: a block runs to the next start, capped at 6 h (at least 3 h); the last block runs as long as the one before it. A hole in the
  record over 6 h isn't bridged.
- Tests: test_wind_waves "fog reach: ..." (1, 4 and 5 h into a 6-hour block; the next block taking over; past the end; 3-hour blocks; holes).
### 9. b_text.py: RMS called "typical miss" (real, low reach)
- Read: wt["loo"], rep["looBy"], mur["rms"] and sh["rms"] are all root-mean-square (big_model.py), labelled "typical" / "typical miss"
  in best_row, the Sharp satellite and Satellite blend rows, and the method paragraph. The accuracy log's "typical miss" is a median.
  These strings land in b_headline.json's "checks" and "method"; make_app_data.py copies only h1, lede and buoyEnd, so the app
  doesn't show them today.
- Rule: name the statistic, in plain words: "root-mean-square miss (an average that counts big misses extra)", the gloss once per
  item. No new statistic computed (big_model.py untouched).
- Seen, not changed (not in the finding): web/app.js's Accuracy check line (~2580) and the temps note (~5866) show app.json's
  stats.loo, the same RMS, as "typical miss" / "usually within". Worth the same fix (words, or publish a median) in an app change.
- Tests: test_pipeline_fixes "9 ..." (no RMS number followed by "typical"; the plain-words name is there).

## Results (local, no network)
- py_compile on every changed .py; node --check web/app.js: clean.
- test_pipeline_fixes 34 passed, 0 failed; test_wind_waves 22 passed, 0 failed; test_now_clean and test_heads ALL PASS (unchanged).
- Not run here: test_blend_fallback (runs the whole map build; its 4a check was changed for t16) and every browser test.
- For the lead: add "test_pipeline_fixes.py" to tools/suites.json "gate". App functions changed: unpack() (t16) and fcSure()
  (null zone score); browser checks worth running: test_temp_wide, the history slider (setDay), the current forecast card.

## Review follow-ups (Dec 15, 2026, on PR #46)
- 1 (HIGH) t16 broke old apps. An app.js from before this branch has no t16 in unpack() and reads t16 bytes as chlorophyll (about
  -20 to 22 F); the iPhone app (mobile/, webDir ../web) keeps its bundled app.js but reads the live site's data. Fixed the way
  temp/temp15 was (v0.18.4): the old keys keep the old t8 maps exactly as before, t16 goes out under new keys.
  - site/data.json: "cube" and "scube" are t8 (T) again; new "cube16" and "scube16" (T16), appended to the key order.
  - history.json: back to {"v": 1, ...} with no "scale"; each day keeps "t" (t8, the same fill as before) and adds "t16" (the same
    fill of the t16 maps). Built by make_app_data.history_days(D) so it can be tested. The file is about twice the size.
  - web/app.js setDay(): unpack(d.t16 || d.t). No other web/ reader of cube, scube or history.json (app.json has neither).
  - tools/test_blend_fallback.py 4a: back to an exact match of the reference history days, ignoring only the new "t16" key
    (the t8 "t" must be byte-identical to the reference build); the hist_alike() scale-tolerant compare is gone.
  - Tests: test_pipeline_fixes "4 old reader: ..." (t8 only, ignoring unknown keys: 55-80.4 F, byte-identical to the old fill) and
    "4 new reader: ..." (50, 52, 53 F from "t16").
- 2 (MEDIUM) "every quarter" blanked a whole grid's drift when a radar outage covered one quarter (cellsDay 0, "24-hour average: -").
  Now per cell: 2/3 of the covered hours AND the cell's covered hours span at least 18 hours first to last (0.75 of the window when the
  window is shorter). A 6-hour gap mid-window keeps the cell; hours 0-16 only (span 16) or 7-24 (span 17) don't.
  Tests: "6 day: a cell with a 6-hour gap ...", "... hours 0-16 ...", "... hours 0-18 ...", and a whole-grid outage over hours 7-12
  (blank rows, and rows missing) keeps cellsDay 16.
- 3 (LOW) The app said "last 3 hours" whatever nowHours was. New curHoursTxt(c, short) reads nowHours from the grid used (1-3; an older
  file without it, or anything else, reads 3 as before): "last hour" / "last 2 hours" / "last 3 hours" on the harbor current line,
  "last hour" / "last 2 h" / "last 3 h" in the tap readout. model_currents.py: now_hours() makes the model's "now" average as many
  hours as the fresh 6 km radar's (when it ends at the radar's hour; else 3), the check's model window (sf) uses the same count, and
  the grid is stamped nowStart and nowHours = len(now_files) (was a fixed 3).
  Tests: "5 model now: ..." (now_hours() and the stamp in the source) and "6 app: ..." (curHoursTxt run in node outside any page).
  The browser check of those two lines is left to the lead.
  Browser tests that matched the fixed words now accept 1-3 hours: test_v096 readout_says_hf_radar, test_v182
  ensenada_current_says_what_it_is (not run here).
- Results: py_compile and node --check clean; test_pipeline_fixes 60 passed, 0 failed (needs PYTHONIOENCODING=utf-8 on this Windows
  console: currents.py prints an arrow; that was so before these changes); test_wind_waves 22 passed, 0 failed.
  Not run: test_blend_fallback (stops at os.symlink on this Windows account, WinError 1314, before section 4; run it on Linux/CI),
  test_temp_wide (a Playwright browser test; it doesn't read cube, scube or history.json).
