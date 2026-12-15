# Retired tests

Old tests retired Dec 15, 2026 (owner's decision): they test behavior that has since changed on purpose. Kept for history; not run. A test here can come back if rewritten for today's app.

- test_v074.py: the map button stack now has 5 buttons, so the old stack-above-tab-bar layout check fails.
- test_v077.py: the bottom bar's map-style and option lists have changed.
- test_v080.py: the Heads up box and Temps bar wording and the tap-to-open-Today behavior have changed.
- test_v085.py: the folded view bars now read differently (new summary text).
- test_v090.py: the upwelling note and Temps bar line wording have changed.
- test_v097.py: the map now has 5 buttons (not 4), and the SD / full-name top bar and fonts have changed.
- test_v110.py: the old Today box (#nowFacts) was retired.
- test_v130.py: Settings was reworked (new groups placement and wording).
- test_v140.py: the Groups tab and the What's new tab count have changed (new tabs).
- test_v181.py: the reserve and closure readout wording has changed.
- test_v182.py: the old #nowFacts box is gone, and a 200-char cut hides Dana Point in the Long Beach bait list.
- test_v183.py: the licenses page now links a fourth file (CAPACITOR-LICENSES.txt).
