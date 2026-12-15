# Next tide cut off on a 320 px Plan tile, branch tide-320

Source: Duet's Dec 14 re-check ("next-tide text is cut off on a 320 px Plan tile (day now leads)"); Kyle's job 2, Dec 14 evening.

## Spec
- Home's Plan tile shows up to two facts, a line each (the next tide; the next morning's wind and seas). On a phone 380 px wide or less,
  a fact that doesn't fit its half-width tile wraps onto a second line instead of being cut with "…". The words don't change.
- Wider phones keep one line each, as now (the facts fit there).
- All four looks; Bright sun's bigger type included.

## Tests first
tools/test_home.py (already in the gate, so the lists need no change): at 320 x 568, Day and Bright sun, the next tide on another day
("Sat 3:02 AM High 4.2 ft") and the morning line show whole (no line narrower than its text). Before the fix: both fail
(each line 108 px wide, cut).

## Log
- Before the fix (local, pinned data): test_home 161 passed, 2 failed (the two new checks).
- Fix: home.css, at 380 px or narrower the Plan tile's facts wrap instead of ending in '…'. test_home 163 passed, 0 failed (local, pinned data). Seen in the 320 px shot, not this job: the Map card's current value ('SLIGHT UPHILL') is cut at 320 px (noted in the tracker).
- Review (Dec 14): wrapped, the tide line pushed the wind line below the 126 px tile. The test now also checks each line's bottom against the tile and the clipped box (failed 161/2), and at <=380 px the tiles grow (minmax(126px, auto)): test_home 163/0.
