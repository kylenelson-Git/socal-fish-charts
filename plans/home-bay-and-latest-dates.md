# Home picture's dark bay, and dates on "latest" labels

Source: Kyle's iPhone, Dec 15 (live site, home port Mission Bay, Day look, Temps on satellite day Dec 13).
Status: diagnosis and mockups for Kyle's approval. No code changed yet.

## 1. San Diego Bay draws near-black on Home's map card

### What the live data says (Dec 15 build, 15:21Z; temperatures from Dec 13's satellite, tuned to 22 buoys)
- Home's scale for Mission Bay: 69.0 to 71.5 °F (fitRange over the picture's water points).
- The chart inside San Diego Bay: 68.2 to 68.5 °F (Coronado bridge 68.2, Chula Vista 68.3, far south 68.5, Shelter Island 69.05).
- Down the coast: Silver Strand surf 69.2, Imperial Beach 0.5 nm 69.35, 2 nm 69.95. Open water off Mission Bay: 70.4.
- Satellite day Dec 13 alone: the bay 68.0 at the bridge, about 69.3 farther south.
- The bay is really colder. NOAA's tide station in the bay (9410170, Broadway Pier) read 65.5 to 66.4 °F on Dec 13
  (66.0 on average) and 65.7 °F at 7:30 AM Dec 15. Open-coast buoys read 70 to 71.
- None of the 22 tuning buoys is inside a bay, so the chart's bay is still about 2 °F too warm.

### Cause
- Not bad data. No 55.0 floor, no stale file, no fill. The values are real and pointed the right way.
- It is the stretch. The bay is under 2% of the picture, so fitRange's 2nd percentile cuts it off at 69.0.
  Everything below 69.0 takes the scale's first color.
- That first color is the ramp's own end, #2a0b6e (deep indigo). The key shows the same color.
  At full strength on the Day look's cream page it reads as near-black.
- The Silver Strand strip is the same thing at 69.0 to 69.4: the bottom 15% of the scale, dark blue to indigo.

### The main Temps map
- Same clamp (app.js Water.createTile): values outside the range take the end colors.
- The bay looks lighter there for two reasons. Its range at the same view is 68.0 to 71.5, because computeRange counts
  the grid over land too (inland points read about 68.3). And the layer draws at 80% over the chart.
- So the two scales disagree for the same water, though the code says they should not.

### Past decisions this touches
- README.md (Home, v0.29): "The Map tile's picture is fit to its colors by the Temps map's own rule (`fitRange`) with a
  °F scale on it, and its chip says the same day for the temperatures as the stamp up top, orange once that's before yesterday."
- web/app.js, above fitRange: "The Temps map's rule for what's on screen, and Home's picture's (home.js), so the two never disagree."
- plans/: no decision about bays, estuaries or harbor water. The only hit is the bait note (barge names).

### Options
- A. Wash the outside water (recommended). Keep the fit on open water. Water colder than the scale draws as the cold end
  color washed 60% toward white (pale lavender). Water warmer draws as the warm end washed the same way. The scale gets a
  pale cap on that end and its label reads "<69.0°F". It is still true (the bay is colder), it never looks like a hole,
  and open water keeps all its colors.
- B. Widen the scale to all the water (min to max, to the half degree). Mockup: 68.0 to 71.5. The bay turns dark blue
  instead of indigo, but the open water loses about a third of its colors, and one cold bay would flatten every picture.
- C. Grey or blank the bay. Not recommended: the cold water is real, and a blank says "no data".

### Proposed behavior (option A)
- Home's picture only. Water more than 0.05 °F past an end of the scale is washed. Land is drawn over it as now.
- The scale gets a washed cap on each end that has such water, and "<" or ">" on that end's number.
- The picture's aria label says "colder than 69.0 °F in the bays" when the cap shows.
- Night vision ramp: the same wash toward its own light end.
- Separate fix, same release: computeRange skips grid points on land, so the Temps map's scale matches Home's.
- Later, for accuracy (Kyle's call): add NOAA station 9410170's water temperature so the chart's bay is tuned to it.

### Tests first (tools/test_home.py, failing before the fix)
- `home picture: water below the scale is washed, not the end color` (pinned data with a 66 °F bay patch: the bay's pixels
  are lighter than the key's first color).
- `home picture: the scale shows a cold cap and "<" when water is below it`.
- `home picture: no cap when all water is inside the scale` (today's open-water case).
- `temps map: the scale ignores land points` (tools/test_home.py or test_v085.py: same view, Home's range = Temps map's range).

## 2. Dates on "latest" labels

### Where the text comes from
- The folded Temps bar: web/app.js foldSum('temps') builds "🌡 Temperature · " plus the text of the chosen button in
  #srcPick (web/index.html: "Best guess", "Latest satellite"). It has no date today.

### Every map label that says "latest", and the date each has
- Temps bar button "Latest satellite" (index.html). Date: HIST.days[dayIdx].day (newest: Dec 13).
- Folded Temps bar "Temperature · Latest satellite" (foldSum). Same date.
- Not "latest" but same gap: folded "🟢 Water color". Date: D.chl.days (now Dec 2 to Dec 11, each spot's newest clear look).
- Already dated: the stamp ("Temps Dec 13 · buoys ..."), the open bar's slider label ("Dec 13 · 69% clear"), the legend when a
  satellite day is shown ("· Dec 13"), the currents note (curWhen()). The Satellite view is aerial photos with no single date.
- Other "latest" words, not map labels: buoy readout "latest 69.8°F" (b.t), buoy table header "Latest", Ready for the boat
  "Currents (the latest radar and the model)" (C grid's nowEnd), the Temps line's fallback "the latest reading". No change.

### Proposed labels (format: "Mon D", the app's lab())
- Folded bar, newest satellite day: "🌡 Latest satellite · Dec 13" ("Temperature" drops: the icon says it, and the
  longer line cut off behind the warning sign).
- Folded bar, an older day on the slider: "🌡 Satellite · Dec 10" (not "Latest").
- Folded bar, water color: "🟢 Water color · Dec 2–11" (one month: "Dec 2–11"; two: "Nov 29–Dec 3"; one day: "Dec 11").
- Folded bar, Best guess: unchanged ("🌡 Temperature · Best guess"). Question for Kyle: add "· Dec 13"? It is tuned to
  today's buoys, so a satellite day there could mislead.
- The open bar's "Latest satellite" button: unchanged; the slider label under it already gives the day.

### Tests first (tools/test_v085.py, failing before the fix)
- `temps bar folded: newest satellite day reads "Latest satellite · Dec 13"`.
- `temps bar folded: an older day reads "Satellite · <day>", never "Latest"`.
- `temps bar folded: water color reads "Water color · <first>–<last>"`.
- `temps bar folded: best guess unchanged`.
- tools/test_blend_fallback_app.py: its fold check still passes (a blend build has no satellite days).

## Mockups (live data, 390x844)
C:/Users/19496/AppData/Local/Temp/claude/s/294303430996/scratchpad/mockups/
- home-card-before.png, home-card-after-wash.png (option A), home-card-option-widen.png (option B)
- bar-sat-before.png, bar-sat-after.png, bar-chl-before.png, bar-chl-after.png
- temps-map-best-live.png (the main Temps map today)
