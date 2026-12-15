# Small boat flag names the limit that is over, branch small-boat-flag

Source: Duet's Dec 14 review of Sunday's Small boat plan at Point Loma; Kyle's job 3 (Dec 14 evening): "add a test that proves the order is
right; fix only if it fails". Duet, relayed by Kyle: no reorder wanted, the plain flag stays (Kyle's decision: Small boat limits are a plain
flag, "Over your 15 kn limit at 10 AM", no "No-go").

## What the review saw
1. A 10 kn wind read as flagged over the 15 kn limit. Cause: when only the seas were over (4 ft against 3 ft), the flag still read
   "over your small-boat limit at Zuniga Shoal: wind to 10 kn, seas to 4 ft", listing the wind with what was over.
2. Zuniga Shoal first at 4 ft with the 2 ft spots after it: the order is right under the plain-flag decision; confirmed it gets the flag.

## Spec
- Small boat never changes the spot order.
- The flag (the top line for the first spot, the note for a later spot) says which limit is over and which is inside:
  "seas to 4 ft, over the 3 ft limit; wind to 10 kn, inside the 15 kn limit" (what's over first). Same limits, same words otherwise.
- A spot under both limits gets no flag.

## Tests first (tools/test_plan_words.py, in the gate)
Point Loma, 25 nm, each spot's wind and seas pinned: order with Small boat on = off; the first spot at 4 ft is flagged for its seas; a
later spot at 4 ft gets its own note; 10 kn is never called over a limit; spots at 2 ft and 10 kn get no flag.

## Log
- Before the fix (local, pinned data): 35 passed, 4 failed (the two wording checks for the first and a later spot, both ways). The block
  first unpinned the page with fix(null), which changed a later check; it now ends on the page's own pin.
- Fix: app.js smallLimTxt() used by the first-spot flag and the later-spot note. test_plan_words 39 passed, 0 failed.
- Review (Dec 14): the harbor's own flag kept the old words; now all three flags use smallLim(): "seas to 4 ft (over the 3 ft limit) and wind to 10 kn (inside the 15 kn limit)", gusts too at the harbor (parentheses, since '; ' separates flags). Harbor test added, failed first. test_plan_words 41/0, test_plan_biting and test_review_fixes ALL PASS; test_numbers fails one water-temperature check locally (unrelated data; GitHub decides).
