# radar-hour-regress: never publish an older radar hour than the valid one already live (Dec 16, 2026)

## The problem (reviewer repros on main, offline)
- currents.py publishes any successful download, even one older than the grid already live. Dec 15 23:35 -> Dec 16 00:41 UTC:
  currents.json 6 km nowEnd 22Z -> 20Z. Dec 16 02:48 -> 03:42: 2 km 01Z -> 00Z, 6 km -> Dec 15 23Z. live_copy() is asked only
  when a download fails, so the newer live grid was never looked at.
- forecast_currents.record() ends the kept 48-day record at the source's newest hour: a cache ending 499270 is cut to 499268
  when the source reports 499268, and saved that way; curfc.json's t0h goes back with it.
- model_currents.py aligns the model's "now" to the 6 km grid; it followed the regressed 6 km grid back to 23Z.

## The rule
- Per grid (2 km and 6 km each on its own): a freshly built grid whose nowEnd is older than the live grid's is not published;
  the live grid is, with its own times, flagged "reused": true, "keptNewer": true and "freshEnd" (the older hour downloaded).
- Equal hour: the fresh grid is published (coverage repairs and late fills come through).
- The live grid is not kept when it is withdrawn (the fresh download reaches its hour but QC left that hour without coverage) or
  expired (its nowEnd more than 12 hours old, check.py's limit for a fresh grid, or in the future).
- curfc.json: the kept record keeps its newer hours when the source lags; the source's own newest hours are read again (late
  fills, and an hour the source now sends empty is emptied: QC withdrawal). A kept end in the future (past now + 2 h, the source
  rule) is not kept.
- model_currents.py / model_depth.py align to the 6 km grid currents.json publishes after that check: a "keptNewer" grid counts
  as the radar's newest hour (a plain reused grid, kept because a download failed, still doesn't).

## Tests (tools/test_pipeline_fixes.py, section 10; gate list, no network)
- both Dec 16 cases through currents.main with fake downloads and live copy; 2 km unaffected when only 6 km regresses and the
  reverse; equal-hour repair; withdrawal and expiry; live_copy asked once.
- forecast_currents.record with a fake source: no truncation, source hours re-read, withdrawal, future end not kept, t0h kept.
- model alignment reads the checked currents.json (6 km at the kept hour, not the regressed one).
