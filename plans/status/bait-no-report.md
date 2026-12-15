# Far harbors: the bait part says there is no report instead of going missing, branch bait-no-report

Kyle, Dec 14 ~9 PM: "We are missing bait reports for Oceanside harbor (if possible) and all the harbors north of Dana".

## What we found
The only bait source is Everingham Bros.' public sheet (San Diego Bay, Mission Bay, Dana Point). A Dec 14 web search found no readable bait
report for Oceanside or any harbor from Newport to Santa Barbara; operators are mostly unknown and the phone numbers found are unconfirmed.
Real coverage needs a person to ask locally (open item in the tracker).

## Spec
- A harbor within 40 nm of a barge (Oceanside, Newport, Long Beach, San Pedro...): as before, "X doesn't post its bait online. The barges that do:" and the list.
- A harbor with no barge within 40 nm (Santa Barbara, Ventura, Channel Islands, Marina del Rey, Redondo...): the bait part shows
  "X doesn't post its bait online, and no bait barge within a run of it does." No far barge rows, and no Everingham links under it.
  (Before: the part was hidden.) "All bait reports" from the bait card still lists every barge.

## Tests first (tools/test_bait_card.py, in the gate)
Santa Barbara, Ventura, Marina del Rey: shown, says so, no rows, no Everingham note. Oceanside and San Pedro: still list the barges.

## Log
- Before the fix: the three far-harbor checks failed (part hidden). After: all 5 new checks pass. Six other checks fail on this PC only
  because the test clock is pinned by the gate on Linux (report age); GitHub decides.
