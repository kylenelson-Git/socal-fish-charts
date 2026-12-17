# Rockfish depth limit overlay (P2, approved Dec 16, 2026)

Southern California U.S. waters only: Point Conception (34°27' N) to the Mexico border.

## What the angler gets
- Map > Layers: "Rockfish depth limit (50-fathom line)". Off by default; saved like the other switches (`S.rf`).
- While on, the 50-fathom line is drawn only when a verified rule uses it: yellow dashes on a black casing in its own pane
  above every base and overlay (Chart, Bottom, Satellite, Temps, Water color, Wind, current arrows, reserves), with short
  ticks pointing to the side where boat-based take is prohibited. No fill, ever; the mainland path is never closed.
- An on-map chip (bottom left) names the state; tap it for the full dated text; its ✕ turns the layer off (only `S.rf`:
  reserves and every other layer stay as they were). The chip lifts clear of the map credits when they grow.
- States, all distinct:
  - `line` (verified, line applies): line + ticks. "Boat-based take of [group] prohibited [seaward/shoreward] of this line,
    [dates]." plus any other group's dated rule (closed / no depth limit).
  - `noLine` (verified, no depth limit or closed): no line; the dated rule text.
  - `unverified`: no rule in the data for that Pacific date (all of 2027 for now; the data never carries 2026 forward): no
    line, and says so.
  - `outside`: the map's center is outside the coverage (north of 34°27' N, Mexican waters, far offshore).
  - Every verified text ends "Shore anglers and spear divers are exempt. Exclusion areas and reserves still apply. Verified [date]. Check CDFW before fishing." A
    verification older than 7 days also says how many days. Never the words "open" or "legal".
  - The data file failing to load says so (no line) and tries again the next time the switch is turned on.
  - A rules file that fails its checks (an unknown or missing mode, a bad side, a line id with no line, a bad or reversed date,
    overlapping rules, an unknown group, no revision, no coverage) is `unverified` on every day: only an explicit `allDepths`
    rule ever says "No depth limit".
  - Offline: `sw.js` serves the copy with the higher `revision` of the two it keeps (data cache, installed shell); the chip
    then reads "… · saved copy, verified [date]" and the text "Saved copy, verified [date]".
  - Two groups under different rules (Oct-Dec) are both named in the collapsed chip ("shelf/slope: … · nearshore: …").

## Data: `web/data/rockfish.json` (copied into the gate fixture, like `pipes.json`)
- `lines[0]` id `rca50`: 50 CFR 660.72, transcribed by `pipeline/rockfish_line.py` from the eCFR XML kept at
  `pipeline/sources/ecfr-50cfr660.72-2026-12-15.xml` (eCFR "up to date as of" 2026-12-15, fetched and verified 2026-12-16).
  8 pieces, 155 segments: mainland (660.72(a) points 138-201, 64 points, open) and closed rings for the northern Channel
  Islands (c), San Clemente (d), Santa Catalina (e), Santa Barbara Island (f), Tanner Bank (g), San Nicolas (h), Cortes Bank (i).
  Our own piece ids; `cfr` keeps the provenance. Points as the CFR lists them (rings repeat the first point; mixed winding).
  `shoreward` ('left'/'right' of the listed order) per piece: rings by signed area (interior is shoreward), mainland 'left'.
- `revision`: YYYYMMDDnn, raised with every edit and never lowered (offline the highest kept copy wins). `groupsShort`: the
  chip's group names. The pipeline regenerates the file and the fixture copy byte for byte (tested).
- `rules`: `{effectiveFrom, effectiveTo, jurisdiction, speciesGroup, mode, lineId, prohibitedSide, sourceUrl, sourceVersion,
  verifiedOn}`, dates inclusive, as Pacific calendar days (America/Los_Angeles, never UTC). Modes: `closed`, `allDepths`,
  `line` (with `lineId` and `prohibitedSide` 'seaward'/'shoreward'). 2026, 14 CCR 27.45(a), CDFW Groundfish Summary updated
  June 23, 2026 (re-checked Dec 16, 2026), groups `nearshore` (nearshore rockfish, cabezon, greenlings) and `shelf` (shelf and
  slope rockfish, lingcod):
  - Jan 1-Mar 31: both closed. Apr 1-Jun 30: both all depths. Jul 1-Sep 30: both prohibited seaward of the line.
  - Oct 1-Dec 31: shelf prohibited shoreward of the line; nearshore closed.
  - 2027: nothing (pending CDFW). An in-season change is an edit to `rules` (and the fixture copy) with a new `verifiedOn`.

## Code
- `web/rockfish.js` (loaded before app.js; not minified by the deploy): `window.sfcRockfish` = pure helpers (`pacificDay`,
  `status`, `ticks`) and `start(kit)` returning the controller (`set`, `redraw`, `drawn`, and `at` for tests). It owns its pane, renderer,
  layer, chip and data load. app.js only: `S.rf`, the checkbox, `RF.set(S.rf)` in `apply()`. Missing module: the switch hides.
- sw.js shell: add `rockfish.js` and `data/rockfish.json` to FILES at integration (until then they're cached on first use).

## Tests: `tools/test_rockfish.py` (gate)
Synthetic and offline; only the public `window.sfcRockfish` API, element ids and the DOM (works on esbuild-minified code; the
test also tries an esbuild-minified copy of rockfish.js). Data integrity (counts, box, sources, first/last waypoints by hand
from the eCFR text, rules contiguous through 2026, nothing in 2027); Pacific-midnight boundaries Mar 31/Apr 1, Jun 30/Jul 1,
Sep 30/Oct 1 (side flips), Dec 31 2026/Jan 1 2027 and dates through 2027 unverified; ticks on the right side for a point either
side of each piece and all ticks against point-in-ring; drawn over each base layer; the chip's ✕ leaves reserves alone; no
"open"/"legal" anywhere in the layer.

## TODO
- Groundfish Exclusion Areas (50 CFR 660.70(t), 14 CCR 27.50): separate optional piece, not in this build.
- 2027 rules when CDFW posts them (with a red-team pass on the dates and sides).
