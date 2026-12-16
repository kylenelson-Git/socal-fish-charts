# Chlorophyll breaks: no false fronts at joins (Dec 16, 2026)

Problem (independent review): the break (front) lines and cells on the water-color maps show fronts that are only joins.
A. Dates and sources are smoothed together before the cells next to a join are masked (big_chl.py nsmooth/cgrad, then
   seams()): a flat 0.10 vs 0.30 mg/m3 join between two dates gave 628 false break cells on the composite.
B. Sentinel-3's west-edge join (big_cfg.join_s3_edge) shifts and feathers the afternoon fill toward Sentinel-3's level. That
   is right for the displayed map, but the shift fades over 40 columns, so a flat field gets a ramp, and the ramp reads as a
   front: flat 0.10 OLCI beside 0.20 calibrated Aqua (patchy western coverage) gave 19 break cells, 0.10/0.30 gave 49.

Wanted (break detection only)
- Each gradient is taken inside one look: one date and one source group (Sentinel-3, or the matched afternoon fill), kept
  apart through both smoothing passes; cgrad's full 3x3 neighborhood must lie in that look.
- The values the gradient reads are the calibrated sensor values before join_s3_edge: Sentinel-3 where it saw, the matched
  afternoon satellites where not. Same for the daily maps and the composite.
- A genuine break inside one look on one day still shows (daily and composite).
- Unchanged, byte for byte: the displayed values (ccube, b_chl_comp.npy), cage, cagedays, cstats, notes, labels, crange and
  every date. Only cbrk, cbrkCell, cedge and cedgeCell may change.

Tests (tools/test_chl_fallback.py, big_chl.py on made-up files): day 0 only, OLCI where c >= S3_JW and r >= 186, Aqua where
c < 74 and r < 197 (165 shared sea cells), no VIIRS; flat 0.10 OLCI / 0.20 Aqua and 0.10 / 0.30: zero break cells and zero
lines on the daily and composite maps. Two dates (a real break on day 0, a flat 0.30 patch on day 1 over the east): no break
along the date join, the day-0 break kept. Reference patch for A: reviewed issue comment 7762066919 (made on 409a12fe).
