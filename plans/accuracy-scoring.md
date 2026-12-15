# accuracy-scoring: honest labels and a fair baseline (Dec 15, 2026)

## (a) The water temperature score is a near-shore score
- Where it comes from: the build's hidden-buoy test (big_model.py "loo", the "usually within 0.3-0.5°F" in the temps panel and
  Settings > About the data) uses the numbered buoys only; of the 22 with fresh readings most are within about 15 miles of the
  mainland (median about 17 km; 46047 Tanner Bank and 46219 San Nicolas are the only far ones). The accuracy log's score
  (tools/accuracy_log.py temp, the Settings > Accuracy tile) uses every station with a water reading, piers and harbor
  stations included. Neither checks the offshore banks.
- Rule: it is labeled "near shore" wherever it shows: the Settings accuracy tile, the temps panel line, the "Accuracy check" line,
  and accuracy.json (a "tempWhere" line the app reads; "near shore" when it's missing).

## (b) The current forecast and "same as now" are scored on the same checks
- Before: the forecast's "right way" counted checks where the radar and the forecast each ran 3 cm/s or more along the coast;
  "same as now" (the reading held still) counted checks where the radar and the held reading did. Two different sets of cells
  and hours, so the comparison wasn't fair (tools/accuracy_log.py cur_stats and pipeline/forecast_currents.py score()).
- Rule: both count only checks where all three run 3 cm/s or more: the intersection. n is that count for both (nh = n).
  The rms misses already used the same checks.

## Tests (tools/test_accuracy_scoring.py, gate list, args "none")
- cur_stats on made-up pairs: forecast and held scored on the same checks; a check only one of them passes is left out of both.
- forecast_currents.score() on a made-up radar record: n == nh at every lead.
- summarize(): accuracy.json says "near shore"; app.js labels the score "near shore" in all three places.
