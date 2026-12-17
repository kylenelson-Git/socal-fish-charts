# radar-axis-check: radar hours always carry their own time (Dec 16, 2026)

## The problems (independent review, pipeline/forecast_currents.py)
1. fetch_ndbc() labels NDBC's reply with the time axis read a request earlier; NDBC serves a rolling window by index, so if
   it moved an hour in between, every hour of the reply is stored one hour early. place() checks only the lat/lon counts.
2. A short reply skips the spare source: cache ends at 100, both sources list 101, the freshest answers 200 through 100 only,
   and 101 stays empty although the other source lists it.

## The fix (reviewer-approved scope "A")
- fetch_ndbc(): the reply's own time, lat and lon (u's and v's, which must be the same) must be the indexes asked for, else
  the reply is refused (as any failed source: down for this run, the next source takes the chunk). Cold starts included.
- place(): a reply must be on the record's grid lines (values, not only counts) and its u and v the hours and grid it lists.
- Hours a reply holds outside the hours asked for are not used.
- Omitted suffix: after the normal reads, hours past both the kept record's end and the newest hour any reply held, up to the
  newest hour listed, are asked once of a source still up that lists them and didn't answer last (one request, no retry:
  at most one extra request per grid per build). Hours a source sent, blank or thin, and hours in the kept record (earlier
  withdrawals) are never asked again. Healthy builds ask exactly what they asked before.

## Tests (tools/test_pipeline_fixes.py, section 11; fake HTTP under polite's count, no network)
- shifted NDBC window refused (warm, cold, alone and with CoastWatch); u vs v axes; reply lat vs axes; grid vs record.
- omitted suffix recovered from the spare; blank/thin hours sent stay; earlier withdrawals stay.
- requests per host per mode (warm, cold, NDBC fresher, spare down, primary down, short reply, spare failing).
