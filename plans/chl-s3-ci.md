# Sentinel-3 chlorophyll: add sector CI (Dec 15, 2026)

Problem: fetch.py asks only CoastWatch sector DI (west limit 120.036 W), so 19,507 of 20,276 cells of the map's western strip
(Dec 4-5) have no Sentinel-3 value; only the afternoon satellites fill it. Sector CI (noaacwS3A/S3BOLCIchlaSectorCIDaily) covers it;
on Dec 1-14 all 1,688 overlapping valid S3A pairs matched exactly.

Wanted
- Fetch CI for S3A and S3B (feeds m_S3A_CI, m_S3B_CI; same user agent, pace, throttle and failure handling) over the west strip.
- One Sentinel-3 field per satellite and day before big_chl's filtering (pipeline/s3join.py): DI wins where both have a value;
  CI fills where DI has none; each sector keeps its own date (a CI day with no DI that day is its own pass).
- A missing CI tile, a failed CI download or a different CI timestamp never blocks or overwrites DI. CI is optional (not in CHL_OK).
- Finer coverage kept; no feathering or smoothing at the join: a real break across it survives, cloud edges at the join add no
  fake edge (a CI-only pass is not "cloud" east of its own data).
- heads.py: VIIRS/Aqua data age is tracked apart from HTTP success: a 200 whose newest day is old is "stale" in status.json.

Assumptions to check: CI dataset ids above; CI reaches west to 120.6 W and east to at least 119.94 W (the request's east end).
