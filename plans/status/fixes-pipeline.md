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
