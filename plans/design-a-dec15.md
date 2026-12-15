# Design A, branch design-a (Kyle approved Dec 15, live review)

Five changes. Plain words; each has its own tests first (tools/test_design_a.py, in the gate list), then the fix.

## 1. The map opens on your home port
- Today the map always starts at one fixed view off Dana Point (CFG.start), whatever your harbor.
- Now: the first time the map shows after the app starts, it is centered a few miles outside your home harbor, close
  enough in (zoom 10) to see its nearby grounds. The harbor itself is always on screen, Ensenada and Santa Barbara too.
- Panned or zoomed, the map keeps that view for the rest of the session (a reload in the same tab included). A fresh
  start of the app opens on the home port again.
- Picking another home port moves the map to it.
- A shared spot link, a group's spot, a notification or anything else that shows a place still wins: the home port
  never moves the map off a place a link asked for.

## 2. Current forecast: the live score on the card
- The current card said "right about 9 times in 10 this far out" (the forecast re-run over the last two weeks, a
  backtest), while Settings › How accurate showed the live score (73% a day ahead, checks since Dec 10).
- Now the card says the live score, the same number as Settings: "Right 73% of the time a day ahead (live checks since
  Dec 10)." The backtest moves to the small print, named as a backtest.
- Until there are enough live checks (the same number Settings waits for: accuracy.json's show.cur, 30), the card shows
  the backtest, labeled as one, plus "live checks so far: n". Card and Settings never disagree.

## 3. Plan's wind: forecast, and how the measured wind is running
- The Plan wind card (and Home's Plan tile) say their morning wind is a forecast: "This AM forecast: ESE 4 kn, 1 ft".
- When the nearest wind station within 25 nm (Home's Wind cell's station) has a reading under 3 hours old, and the wind
  map's forecast for that same station's spot, at the forecast hour nearest the reading, differs by 5 kn or more,
  the card adds "Running 6 kn over forecast at Quivira Basin (11 kn measured 11:00 AM, 5 kn forecast there)".
  Same place, same time, the station named. Under 5 kn: nothing added.

## 4. Waves: nearshore and outside, both named
- Home's Waves cell showed the nearest buoy, often a sheltered nearshore one; other screens showed outside buoys.
- A buoy is "nearshore" when its name says so, or it is a pier or shore station, or it sits in water under 200 ft;
  else "outside".
- Home's Waves cell: "1.6 FT / Nearshore / 2.6 ft outside" (each within 25 nm and under 12 hours old). With only one,
  that one, named nearshore or outside. With neither, as before. Fits 320 px.
- Plan's Now card details: one row each, "Waves nearshore" and "Waves outside", with the buoy's name.
- Map: the tap readout says "forecast seas"; a buoy tapped on the Wind map says "nearshore buoy" or "outside buoy".
- Log a catch / a catch's conditions: the waves saved name their buoy and say nearshore or outside.

## 5. One data stamp for the temperature map
- One helper, tempsStamp() in app.js (exported to Home and the pages as A.tempsStamp), makes the stamp:
  "Best guess · buoys 7 AM today · satellite Dec 13" (a build without NOAA's sharp map: "satellite blend Dec 13").
- Used on Home's map tag, the map's status pill and Plan's temperature chart card. Home's tag shows it on two lines
  ("Best guess", then the rest) so it fits 320 px.
- The Temps bar (another branch, home-bay-latest-build, adds "Latest satellite · Dec 13", "Water color · Dec 2–11" and
  "Best guess · Dec 15") can call the same helper: tempsStamp().parts gives each piece.

## Release
v0.36.21, shell sfc-shell-v135, one NEWS line.
