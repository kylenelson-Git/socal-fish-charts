# Design B (Dec 15): an honest Best bet, and Larger text. Branch design-b

Source: Kyle's live review, Dec 15 (approved both). Screenshots: improve/13-tripplan-made-mb-390-0.png (Best bet: Halibut while its own
counts show 173 anglers kept 1 halibut against 99 calico and 33 bonito) and improve/50-largetext130-home.png (Home at 1.3x text clips
"SLIGHT UPH", the tide time and breaks "MISSI/ON BAY").

## 1. Best bet ranks the fish by what the boats are catching per angler

Today, inside 15 nm, halibut leads unless yellowtail or white seabass look really good (Kyle, Dec 9), whatever the counts say.

- The ranking (rankBite): the landings' trips of the plan's trip length (the same class biteFor picks: half-day inside 15 nm and so on),
  over the newest 7 report days the app holds (usually 3). Each trip is weighted by where it came from and how old it is:
  the harbor's own landing 1, another landing within 12 nm 0.7, a landing 12 to 25 nm away 0.3; the newest day 1, each day older x0.85.
  A fish's rate = weighted (kept + half the released) / weighted anglers. Released fish count half (Kyle, Dec 9).
- Each fish's score = its rate x the water fit at its best place in range (0.6 + 0.4 x fit, as the counts blend does now; fit falls
  to 0 at 4 deg F outside its range), with the small nudge for fish in the user's own log.
- Season fit: the app's only season model is the law (closed fish never ranked). Month tables stay out (Kyle, Dec 12: "Yes, remove month
  rules"), so no month adds or takes away anything.
- Confidence, one word: "strong" (100+ weighted anglers, 3+ trips, 20+ of the top fish, and its score 1.5x the next one's),
  "thin data" (under 40 weighted anglers, under 2 trips, under 10 of the top fish, or no usable counts), otherwise "fair".
- One short line why, from the raw numbers (never the weights): "99 calico kept for 173 anglers this week at Mission Bay landings"
  (released added in brackets). Thin data says so: "Thin data: only 12 anglers on the boats near Mission Bay this week, so this leans on
  today's water."
- Who leads: past 15 nm nothing changes (a prized fish with 5+ in the counts and its water, else the ranking). Inside 15 nm yellowtail and
  white seabass keep their rules (both already need the boats' counts). Halibut leads only when the counts are thin data (or it tops the
  ranking, or it's a bay plan: the boats' counts are the open coast's). Otherwise the ranking's top fish leads, with a line that still says
  what yellowtail was missing.
- Shown: under the plan's title ("Confidence: strong. 99 calico kept ..."), on Home's Your plan card (a "Why" row), in the shared text,
  and in sfcT.plan.last().conf. Only for Best bet: a fish the user picks is planned as picked.

## 2. Larger text

- Settings gets "Larger text": Normal, Large (1.15x), Larger (1.3x). Saved in localStorage with the other settings (S.textSize).
  Backup covers marks, routes, tracks, the log and groups, not settings, so it isn't in Backup.
- Every px font size in the CSS (app, home, logpage, friends, fish) becomes calc(Npx * var(--ts, 1)); --ts on the root is the step x
  the browser's own text size (its default font size / 16, and on iPhones Dynamic Type through -apple-system-body / 17), capped at 1.6.
- Home's cells wrap and never clip at 390 and 320 px, in every look, at every step: the Map card's four values, the Plan tile's tide,
  the port button (no word broken mid-word).

## Tests first
- tools/test_plan_bestbet.py (new, gate): the Dec 15 counts at Mission Bay pick calico, "strong", with the line; thin counts keep
  halibut and say "thin data"; a picked fish stays picked; a busy landing 20 nm off doesn't outvote the harbor's own; the Home card shows it.
- tools/test_plan_biting.py: the checks that pinned "halibut leads inside 15 nm" on 150 anglers and 89 calico now expect calico (Dec 15),
  and the halibut checks run on thin counts.
- tools/test_text_size.py (new, gate): the setting's three steps, saved and restored; text grows by the step on Home, Plan, a map
  sheet, Log book, Groups and Settings; at 390 and 320 px, every look, every step, no Home cell clips and no word breaks.

## Log
