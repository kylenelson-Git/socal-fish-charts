# Water color: Aqua falls back to its usual match instead of being dropped (branch chl-aqua-fallback)

Owner's rule: fresh data first, honest about how good it is.

## What happened (run 49596045046, Dec 15)
- The water-color map's newest day was Dec 11. Sentinel-3 saw only cloud on Dec 12-13 (cover 0) and hasn't posted Dec 14;
  NOAA-20/21 VIIRS are stuck at Dec 5 upstream.
- Aqua MODIS had clear newer days (Dec 12 cover 56%, Dec 13 cover 14%), but every run printed
  "Aqua MODIS: match -0.48 + 0.29x is too large to trust; left out": the measured slope 0.29 is under unusual()'s 0.3 floor,
  and big_chl.py deleted the source. Aqua never reached the hidden-look test.

## Rule chosen
1. The match choice moves into one small function, `big_cfg.choose_match(s_, pairs, fit, default)` (big_cfg so the tests can
   import it; big_chl.py is a script). Unchanged: a source with enough shared clear spots (300) and a measured match that is
   not unusual() uses the measured match (measured True); one with too few spots uses DEFAULT_FIT (measured False).
2. New: when the measured match is unusual(), the source falls back to DEFAULT_FIT[source] (Aqua: -0.486 + 0.600x) with
   measured False, instead of being dropped. It is dropped only if
   - the default is unusual() too, or
   - **bias guard**: after the default fit, the source's median on the spots both saw clear the same day is more than a factor
     of 1.5 from Sentinel-3's median there (either way). A source that disagrees with its own measured match that much is not
     the sensor we calibrated, and the hidden-look test alone can't be trusted to catch it (see below).
3. A fallback source then goes through the existing solo hidden-look test (fine(), the 5% rule) like any other: it is kept
   only if it doesn't make the map more than 5% worse. It is listed in rep["viirs"]["solo"] and rep["viirs"]["match"]
   (with "fallback": the measured line that was refused, and "bias": the guard's ratio).

### Why the bias guard
Aqua reads about 4x Sentinel-3 on Dec 11-12 by whole-pass medians (0.74 vs 0.18). Those medians are over different water
(Aqua 67% clear, Sentinel-3 25%), so they overstate the gap, but the default line only partly corrects a 4x gap: 0.74 maps
to 0.27 (1.5x of 0.18). The hidden-look test grades a source only where Sentinel-3 saw that day, and a source that is mostly
used where Sentinel-3 is cloudy could pass it while being biased in the cloud gaps it fills, which is the area that matters
here. The guard measures bias on the same overlap the match is fitted on, so a 4x-biased source can't pass. 1.5 is the same
order as the tests' accepted typical miss (x1 ~ 1.27) plus margin; a measured match (by construction near 1.0) is never
subject to it, so the measured path is unchanged.

## Telling users
A day built mostly from a fallback source (more than half of that day's clear water comes only from sources on their usual
match) is marked "(Aqua, estimated calibration)":
- app.json chl gets `est`: one entry per `days` entry, the source names ("Aqua") or null. `days` itself is unchanged
  (pace.py parses "Dec 13").
- The app adds " (Aqua, estimated calibration)" after that day's label where the water-color days are shown: the Temps bar's
  water-color line (its newest day), the spot readout's "seen Dec 13", and the data list. No other wording changes.
- big_chl's own day note (cnotes) and the stats text say the usual match was used and why.
Web changes ship as VERSION 0.36.25 / shell v139 in one final separate commit (the lead may renumber).

## Tests first (tools/test_chl_fallback.py, in the gate)
- Aqua pairs with a measured slope under 0.3: kept with measured False and the default fit (unit), and end to end it appears
  in rep["viirs"]["solo"] and rep["viirs"]["match"];
- a source whose default is also unusual is dropped;
- a source biased 4x after the default fit is dropped (unit check; the end-to-end run of it was cut to keep the file inside
  its 900 s gate limit: each big_chl run takes ~5 min on a laptop);
- a fine measured fit is unchanged (same numbers, measured True), and too few spots still give the default;
- the estimated-calibration label: app.json's chl.est and the app's words (pipeline side here; the app check in the same file).

## Replay
The scratchpad holds only the CI logs (per-pass medians and covers), not the run's in/*.csv, so big_chl can't be replayed
offline. Needed: the run's pipeline/in/m_S3A.csv, m_S3B.csv, olci_S3A.csv, olci_S3B.csv, v_N20.csv, v_N21.csv, v_AQ.csv (a
workflow artifact, or a fetch.py run from a machine NOAA answers), then `python big_chl.py` in pipeline/ with b_sea.npy,
b_ds.npy and b_bestF.npy. Look for the "usual match is used instead" or "left out" line, rep["viirs"]["solo"]["AQ"], and
"days kept".

## MUR 403s (read-only; recommendation)
- Two runs of ten (r49531442643, r49596045046) lost MUR: coastwatch.pfeg.noaa.gov answered HTTP 403, and upwell.pfeg.noaa.gov
  was marked dead in the same run. In these logs upwell answered 403 too (baja.py, forecast_currents.py, buoy winds: "HTTP
  Error 403" from both hosts, minutes apart), not 404: fetch.py marks a host dead only on 403/429/5xx/no connection. Both hosts
  refused everything (buoys too), so this is a host-wide block of the runner, not a MUR-specific fault. fetch.py's message
  keeps only the last two errors ("skipped"), hiding the first 403's body.
- User agent: fetch.py passes polite.UA to curl (-A), baja.py etc. via polite.install(); polite.UA is
  "SaltwaterDashboard/1.0 (+site; support@saltwaterdashboard.com)". The ua-fix branch owns user agents; MUR needs nothing
  beyond what it does there.
- Retry/backoff: curl --retry 1 --retry-delay 3 does not retry a 403 (curl retries only 408/429/5xx), and a 403 marks the host
  dead for the rest of the run, so there is no backoff at all. Rate: pfeg 9 requests per build (~338 a day across the
  workflows), upwell 7 per build (budget 3, warned).
- Recommendation: (a) keep the dead-host rule, but for MUR on a 403 wait once (60-120 s, honoring Retry-After) before marking
  the host dead; (b) keep the first error body in the FAIL line so the 403 page's reason is seen; (c) a fixed backup host that
  isn't behind pfeg's front door: NOAA PolarWatch's ERDDAP (polarwatch.noaa.gov/erddap) also serves jplMURSST41 (to verify
  before adding); OSTIA (ostia()) stays the last resort. Impact today is small: fetch.py kept the 1-hour-old MUR copy (KEEP).
