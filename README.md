# SoCal Fish Charts (beta)

A phone-first fishing chart for Southern California and northern Baja: from Newport and Catalina south past the Coronado Islands and Ensenada to Isla San Martín, and out to Tanner and Cortes Banks.

- **Chart:** NOAA's official nautical chart, with soundings in feet, contours, kelp, hazards and lights. It's rendered live by the NOAA Chart Display Service.
- **Bottom:** NOAA NCEI's high-resolution depth mosaic as shaded relief, blue by depth with land in green and tan (gray and dark gray in Layers › Map tone), so reefs, ledges, canyons and sand flats stand out.
- **Satellite:** USGS aerial photos (USDA NAIP, public domain) of the coast and shallows from zoom 10 in, over the color relief: where there's no photo (open water, Mexico) the relief shows, like Navionics' satellite overlay on land and shallows. Set `CFG.esriKey` (a free ArcGIS Location Platform key: 2 million tiles a month, commercial use allowed) to switch to Esri World Imagery, which shows kelp and reef through clear water better and covers Mexico.
- **View buttons with icons** (Chart, Bottom, Satellite, Temps, Wind), a line about each view the first few times it's picked, **quick tips** on a phone's first visit (again from Layers), and a map key that folds away with a tap.
- **Rocks & structure** (one tap in Layers):
  - **Rock (hard bottom):** orange. In California's mapped waters (3 nm off the mainland and around the islands, Malibu and Santa Rosa Island to the border) it's the state's seafloor map: CDFW's hard/soft map from the state's multibeam surveys (`pipeline/rock.py` → `web/tiles/rock`, zoom 9–14, about 6 MB), shown from zoom 9 up. A tap says "rock or reef" or "sand or mud, on the state's seafloor map". Farther out (the outer banks, Mexico) it's the app's own shading where NOAA's depth survey is rough, computed in the browser at close zoom. Checked against 950 NOAA chart bottom samples (`tools/rock_test.py`): the state's map finds the charted rock 2–2.5 times as often as the texture shading (38–52% vs 15–25%), with about the same false alarms on sand and mud (8–13% vs 5–11%); together they do no better than the state's map alone, so in its waters the texture steps aside.
  - **Charted structure:** wrecks (dangerous ones in red), artificial reefs (fish havens), rocks, obstructions and NOAA bottom samples (R rock, G gravel, S sand, M mud), from NOAA's electronic charts.
  - **No-fishing reserves:** CDFW marine protected areas; tapping inside one says so in red.
  - The chart is blended on top, so soundings and contours sit on the bottom texture.
  - Options are gray, dark gray (night) and color, with a contrast slider and a "chart on top" slider.
- **High-spot finder** (Layers, or the 🪨 Rocks & structure view): marks rock piles, pinnacles, humps and bank tops found in NOAA's depth survey, each with the depth at its top and how far it rises above the bottom around it (▲). The search scale follows the zoom: close in it finds rock piles a few feet high, zoomed out the big offshore humps. Checked against the named fathom spots: it finds 13 of the 16 within its depth range (to 3,000 ft) within about half a mile, with the top within a few percent of the spot's depth. **Steep edges** shades drop-offs, ledges and bank edges in purple (slopes over 10°, to 700 ft). Rough-bottom shading now scales its threshold with depth, so deep survey noise no longer reads as rock.
- **Navionics-style depth tools**, computed in the browser from NOAA's depth survey:
  - **Depth highlight:** shade just your range (for example 20–80 ft), in green.
  - **Shallow-water warning:** shade anything shallower than a depth you pick, in red.
  - **Fine contours** every 5, 10 or 20 ft or 5 or 10 fm, with depth labels. "Auto" gets finer as you zoom in.
  - **Crosshair:** live depth, water temperature, current and position under the center of the screen.
- **Target species presets:** yellowtail, bluefin tuna, yellowfin tuna, albacore, striped marlin, wahoo, white seabass, calico bass, sand bass, halibut, sheephead, rockfish and lobster. Each sets a depth band or a temperature band and shows fishing tips with the current CDFW limits and seasons.
- **Temps:** buoy-tuned water temperature, rebuilt every 2 hours from NOAA CoastWatch, NASA JPL MUR and 12 NDBC/CDIP buoys. The Temps bar at the bottom switches between 🌡️ Temperature and 🟢 Water color in one tap, and for temperature between **Best guess** (today's tuned blend) and **Latest satellite** (what the satellites saw on the newest day, with a slider and play for the 6 days before), and always says where the map comes from (satellite days, buoys, how close it usually is). It includes temperature breaks, isotherms, fathom lines, a temperature highlight (for example 61–67°F for bluefin) and water color (chlorophyll from Copernicus Sentinel-3's mid-morning passes, with NOAA-20/21 VIIRS early-afternoon passes filling the spots the morning pass lost to cloud).
- **Current:** measured surface current from NOAA/Scripps HF radar, refreshed every 2 hours. Out past the radar's reach (Cortes and Tanner banks, the far side of the islands, west of 118.3°W) hollow arrows show NOAA's West Coast ocean model (WCOFS) instead, labeled "model" everywhere, with the day's check against the radar where both reach (Dec 5, 2026: 91% agreement on uphill vs downhill out there; closer in only 45%, so the model isn't shown inshore).
  - Arrows on the map show the last 3 hours or the 24-hour average. A button in the right-hand stack turns them on and off with one tap, in any view; it comes back as the kind last picked in Layers. Wind view keeps its own switch, so it opens clean and the arrows go over the wind map only when asked for.
  - Every tap says whether the current runs **uphill** (up the coast toward LA) or **downhill** (toward Mexico), with speed and direction.
- **Tides, sun and moon** for the chosen harbor: NOAA tide predictions with a curve, first light, sunrise, sunset and moon phase.
- **Weather (Today tab):**
  - **NWS marine warnings** (small craft advisory, gale warning) for the harbor's inshore and offshore waters, checked every 10 minutes. An active warning turns the date pill at the top amber or red.
  - **Conditions now:** nearest buoy waves, wind and water temperature, plus **live wind** from island, airport and pier stations.
  - **🌬️ Upwelling ahead:** when the next 3 days of NWS wind at the San Clemente Basin buoy are mild or strong upwelling wind (NW, about 11 kn or more steady), a box says which days and how much the coast cooled in wind like that over the past two years (about 0.5°F mild, 1.5°F strong). A strong one also leads the Temps bar's line; tapping it opens Today.
  - **Wind and seas, next 48 hours** from the NWS forecast grid, plus the **NWS marine forecast** text for inshore and offshore zones.
  - **Wind and waves map layer:** live wind arrows and buoy sea heights on the chart.
- **👥 Crews (Mine tab):** a private group for fishing buddies. Make one in Mine › Crews and send the invite link; tap the water and **👥 Tell my crew** to send a 🔥 hot bite (fish, how many, a note) or a 📍 spot. Crew posts show in the crew's list (Show, Save to my spots, Delete your own) and on the map (bites from the last 2 days, shared spots; Layers can hide them), and new ones pop up as a toast. Each post is scrambled on the phone (AES-256-GCM, bound to its crew) with a key that lives only in the invite link after the #; the crew server (`server/`, a Cloudflare Worker at `scb-api.socalbight.workers.dev`) keeps only scrambled posts, a random crew id and a one-way hash of an access code, and deletes posts after 30 days. A link with the wrong key gets nothing. Nothing goes to a crew unless you send it.
- **Bring your spots from Navionics (Mine):** a box with the steps (Navionics Boating › Menu › Markers, select, Share, Save to Files; the same for Tracks and Routes; Navionics allows GPX export only with an active subscription) and a Choose the files button that takes several .gpx files at once. Names, notes (`desc` or `cmt`), dates and icons come along, routes and tracks too; spots already saved are skipped, so importing twice is safe. Notes show in Mine and when the spot is tapped, and go out again in Send to plotter (GPX `desc`, KML `description`). On iPhones the picker isn't limited by file type (Safari can grey out .gpx files); the content decides. Chartplotter GPX works the same way. `tools/samples/` has Navionics-style files for the test.
- **The view bars fold:** the Bottom, Temps and Wind bars each have a ▾ in the corner that folds the bar to one line saying what's picked ("🌡️ Temperature · Best guess", "💨 Wind · Sun 8 AM · now", "🗺️ Blue map · 1 extra on"); tapping the line opens it again. Each view remembers its own, and a folded Temps bar still shows ⚠️ when there's a heads-up.
- **Bottom view options (the bar above the tabs):** a row of map styles and a row of one-tap extras. Styles: **Blue** (NOAA's color relief), **Depth colors** (every depth range in its own color, worked out on the phone from NOAA's depth tiles: 30, 60, 120, 200, 300, 600 and 1,200 ft breaks, with the numbers in the key), **Sharp** (a side-lit gray hillshade NOAA's depth service makes on request, relief exaggerated so ledges, banks and canyon walls stand out), **Gray** and **Dark**. Extras: depth highlight, high spots, steep edges, rocky bottom, wrecks and reefs. They are the Layers checkboxes by another door, so both stay in step. Temps has the same strip (Breaks, Degree lines, Highlight a range, Fit colors), and its "where this comes from" line is one line until tapped.
- **When NOAA has a bad day:** a feed is never swapped for a different product. A dropped connection is tried again (three times per address, then the next server). Each feed's last good download rides from run to run (a cache of `pipeline/in`), so when a feed won't download the chart is built from that feed's own last good copy (up to 3 days old; buoys 1 day) and the app shows a **Heads up** line naming the older layer, in Today and on the Temps bar. `in/status.json` remembers since when NOAA's servers have answered "unknown datasetID" or "not found" for a dataset (a bare 404 is settled by asking the server's dataset listing, because coastwatch.noaa.gov gives every 404 the same page); after 36 hours the Heads up says it may have been retired or renamed. If the build fails outright the live chart is republished with a Heads up saying so. The chart carries an "as of" time, and past 24 hours the top of the screen says how old it is (this also covers a phone that has been offline). `data/status.json` has the same facts for looking at from outside.
- **Ready for the boat (Today):** a checklist of what will work with no signal (the map around the harbor, the water chart's time, the wind and seas forecast's reach, currents, tides, your own spots) and one button that gets the newest data and tide tables and saves the map around the harbor out to the plan's trip range: zooms 8 up to 12 as far as about 1,200 tiles allows, for the blue relief, the Bottom style in use, the chart and the depth tiles, plus zoom-13 close-ups around your own spots and the plan's inside that range. On the website those tiles then move into their own cache (`sfc-keep`), which the everyday tile cache's trimming never touches and the service worker reads with no signal; a new save hands the old area back to the everyday cache. In the iPhone app they're pinned. Over 120 MB asks for a second tap.
- **Rock tiles:** `web/tiles/rock` and `data/rock.json` (the tile list, and a 0.005° grid of where the state's map has data) from `pipeline/rock.py`, run by hand on CDFW's ds3091 GeoTIFF (the 151 MB zip's 10 m BigTIFF in California Albers, read without GIS libraries); output committed. "Ready for the boat", "Save this area" and "Save the whole map" carry the rock tiles too.
- **Town and pier names:** `data/places.json` from `pipeline/places.py` (run by hand, output committed): coastal towns with positions from NOAA's charts (ENC Direct built-up areas), Mexico's coastal towns from a list (positions good to about a kilometer), and 20 public fishing piers by name, each moved onto the middle of the charted pier it belongs to (NOAA's charts draw every pier but name few). Big and landmark towns show from zoom 8, the rest from 10, piers from 11 with their names on the water side; piers go before small towns, a town's name steps above or below its spot when that's taken, and anything that would still overlap is left out. Layers › Town and pier names turns them off.
- **Save the whole map (Today › Ready for the boat):** every tile of the app's area at zooms 7-10, zoom 11 wherever there's water, and zoom 12 over water shallower than 1,000 ft (coast, islands, banks), for the blue relief, the Bottom style in use, the chart and the depth tiles: about 3,000 tiles, 170 MB. The first tap gives the size (and checks the phone has room, from `navigator.storage.estimate`), the second starts it; it asks the browser to keep the storage (`persist`), can be stopped and finished later (saved tiles come straight back), and goes into its own cache (`sfc-keep-all`) that nothing trims. Remove deletes that cache; the harbor area from Ready for the boat stays.
- **Anchor watch (on hold: `CFG.anchorWatch` is false, so there's no card; true brings it back):** pick a circle (100 to 400 ft) and tap Drop anchor here when the anchor hits the bottom; the ⚓ can be dragged to fix its spot. The GPS then watches the boat, and two fixes in a row outside the circle sound an alarm: a loud two-tone beep (switched on by the tap, through the silent switch where Safari allows), a flashing red screen and a buzz on phones that can. Fixes looser than ±165 ft don't count, "I'm on it" quiets it for a minute, and back inside it stops by itself. The screen stays on (Wake Lock), the swing trail is drawn, the view bars step aside for the anchor's bar (distance, circle, farthest so far, Bigger circle, Stop), and the watch survives a reload. A web page can't wake a locked phone, so the card says to keep the app open with the phone plugged in; the iPhone app can do better later.
- **Wind map (the Wind button up top):** the National Weather Service's gridded forecast of **wind, gusts, seas and rain** for the next 5 days (every 3 hours for 3 days, then every 6), on a grid every 1/8° (about 7 nm) over the whole map, northern Baja included. The colors are worked out per pixel from a lattice of forecast points that neighboring map tiles share, so they run on without seams, and written straight into each tile (no scratch canvas: Safari mixed tiles up or left them blank when one was reused); the forecast reaches one grid cell past its own edge so the color doesn't stop short of the beach. Colors go over the water only, in the app's wind colors (green under 10 kn, gold 10–15, orange 15–20, red 20+); white arrows point where the wind blows; seas and rain show their numbers. A slider with play, Back to now and day names moves through time, and the live station and buoy readings show on top at "now". Wind view shows the weather only: current arrows, spot dots, reefs, reserves, the depth band and fathom lines step aside (they're back in the other views), the bottom goes a soft gray so the colors match the key, and with the crosshair on, the box leads with the forecast you picked (seas, wind, gusts or rain) at the slider's time, then depth, temperature and current in small type. **Tap the water** for that spot's forecast and a 5-day strip (tap a time to show it on the map); other views show a one-line forecast in the tap readout. The file comes with the app's data (about 65 KB over the network), so it works out of signal once loaded, and no phone tells the NWS where it's looking. The day's plan falls back to it when the phone has no saved point forecast. **Wave period and direction** come from NOAA's WaveWatch III model (the global 0.5° run, hourly to about 6 days, via PacIOOS's ERDDAP), interpolated onto the same grid and kept only where the NWS forecasts seas: the crosshair box and the tap readout say "seas 4 ft at 9 s from W" (with "short and steep" when 3 ft or more comes under 7 seconds apart), the Seas labels read "4′ 9s" with a small arrow the way the waves are heading, and the plan gives each spot's seas with their period (4 ft or more under 7 s counts as rough). If the model doesn't answer, wind.json goes out without them and the app shows height alone.
- **Plan for a day (Today tab):** "Plan for" has a button for today and each day the NWS forecast reaches, plus a calendar for later dates; tomorrow is picked to start. Tapping a day makes the plan for it on the phone: that day's wind and seas off the harbor, first light, tides, moon, the season rules in force on that date, and the best spots for the fish within the run picked. The wind map opens on that morning the next time Wind is tapped. Past the forecast's reach the plan still gives tides, light, moon and rules, and says wind and seas aren't forecast yet. Water and currents are today's readings, and the plan says how far to trust them for the day picked. **Trip length** (Half day, Full day, Long day) sets how far it looks from the boat's cruising speed (half an hour, an hour and a half or three hours each way; the speed box is shared with the route tool), every spot shows its run time and the wind map's forecast at that spot for the day (the headline verdict is for the water off the harbor, so the plan adds a warning when a listed spot is rougher: 20 kn or 8 ft seas), the plan says when to leave to be on the first spot at first light, and a long run always includes a spot in the outer half of the range. Depths listed in fathoms count as fathoms, and a depth rule in force that day (rockfish and lingcod seaward of 50 fm through Dec 31, 2026) is a hard line for the spots offered.
- **Live bait (Today tab, and 🦑 on the map):** what the San Diego Bay, Mission Bay and Dana Point bait barges are serving, from Everingham Bros. Bait Co.'s public bait report, with its "as of" time, links to the report, Instagram and their phone, and a line in the plan for today or tomorrow. Read every 2 hours with the rest of the data; reports older than 2 days say "call first". Oceanside's bait isn't posted online, so its harbor shows the other barges.
- **Catch log (Log tab):** one tap logs a catch with the conditions captured automatically: water temperature, depth, tide stage, current, waves, wind, water color, light and moon. It then shows your patterns, how today compares, and "then vs now" at any past catch. Tide comes from NOAA tide tables the app saves each day, so it works out of signal, and includes the tide's swing (big tides run more current); the moon shows its phase icon in the log. Each catch also records its CDFW fishing block number (the number logbooks and fish tickets ask for). "Other…" takes any fish not on the buttons, and it gets its own button next time. **What you saw** (optional): the current you actually had (uphill, downhill, slack, sideways; light to ripping), the water temperature on your gauge and the water color, saved beside the app's readings; **👁 No fish, just conditions** logs a report without a catch (from the 🎣 form or any tapped point). The log then shows how often the app's radar current matched what you saw and how far your gauge runs from the chart. Photos are stripped of their location data. Exports to CSV.
- **↻ Refresh** (Today tab, next to the harbor): gets the newest temps, buoys, currents, warnings, forecasts and live wind right away, says how fresh each one is, and installs a new version of the app if there is one. Home-screen apps have no reload button.
- **Feedback:** tap **beta** at the top (or **Send feedback** at the bottom of Layers and Today) to send an idea, a bug, a fishing tip or a missing spot straight to the developer, with the app version, phone type and screen. Never positions, map views, spots or catches. Out of signal, it waits on the phone and sends itself later. It goes through Web3Forms (set `CFG.feedbackKey`); with no key, Send opens the phone's share menu.
- **Labels when zoomed in:** at zoom 13 spot names add their depth and every wreck and artificial reef says what it is; at 14 bottom samples spell out the chart's words ("Sand, shells"); at 15 named, submerged and charted-depth rocks and obstructions get labels.
- **Mexican waters:** the U.S.–Mexico treaty line is drawn on the chart, and tapping south of it says you need a Mexican fishing license and boat permit. Temperatures, water color and currents run south to Isla San Martín; NOAA charts and NWS forecasts stop at the border.
- **Privacy:** no accounts, no tracking, no cookies, and no server of its own: nobody else can see your spots, not even the developer. The app never sends an exact point anywhere (depths come from map tiles of the area on screen), sharing all your spots or exporting the catch log takes two taps and a warning, logging a catch never sends its position (tides come from saved tables for every station), and feedback is sent only when you tap Send. Marks, routes, tracks and the catch log stay on the phone; "Hide my stuff" hides them for screenshots. Backup and restore to a file, and import GPX from other plotters. See `web/privacy.html`.
- **Tap anywhere** for:
  - position in degrees and minutes, with a copy button
  - NOAA depth at that exact point
  - current, water temperature and water color
  - distance and bearing from Dana Point, Oceanside, Mission Bay or Point Loma
- **Navigation-style tools:**
  - **➤ Go to:** from any spot, mark or tapped point: big bearing, distance and ETA from the phone's GPS, with steer-left/right, a line to the target, an arrival alert, and the screen kept awake. It keeps going if the app is closed and reopened.
  - **Route and ruler:** tap out a run to get each leg's distance and bearing, the total and the run time at your speed. Save routes and export them as GPX.
  - **Track recording:** logs a drift or a run with distance, time and speed, and exports GPX. It records while the app is open on screen; background recording comes with the iPhone app.
  - **Spots:** one tap on 📍 saves your GPS position (or the crosshair) with a name and an icon. Paste spots from a text or email in any common format, import GPX, KML or CSV files, and share spots by link (the spots ride inside the link; nothing is uploaded). **Send to plotter** (Mine) puts every spot, route and track in one file: GPX for chartplotters (waypoints, then routes, then tracks) or KML for Google Earth. On a phone it goes to the share sheet (AirDrop, Files, a card reader); on a computer it downloads. Nothing is uploaded.
  - GPS position and speed, a spot list sorted by distance, and "Save offline" for the map and depth tiles of the area on screen.

Not for navigation.

## Layout

```
web/                  the app (static files; works on any HTTPS host)
  index.html, app.css, app.js, sw.js (offline), manifest.webmanifest, icons/
  native.js           iPhone app only (does nothing on the website): live data, offline tiles, share sheet, in-app browser, app files
  depth.js            reads NOAA depth tiles (16-bit TIFF, LZW) and traces contours: no libraries
  vendor/leaflet.*    map library, bundled so the app works offline
  data/app.json       water temperature, color and lines (rebuilt every 2 hours; the committed copy is only a fallback)
  data/currents.json  HF-radar currents (rebuilt every 2 hours, published with the site, not committed)
  data/now.json       latest buoy waves, wind and water temperature (every 2 hours, not committed)
  data/structure.json charted wrecks, reefs, rocks, obstructions and bottom samples (static; pipeline/static_layers.py)
  data/mpa.json       CDFW marine protected areas (static; pipeline/static_layers.py)
  data/blocks.json    CDFW commercial fishing blocks, ds3204 (static; pipeline/static_layers.py)
  data/rock.json      the rock tiles' list and where the state's seafloor map has data (static; pipeline/rock.py)
  tiles/rock/         rock (hard bottom) tiles, zoom 9–14, California's mapped waters (static; pipeline/rock.py)
  data/history.json   the last 6 days of satellite maps and breaks (every 2 hours, not committed; loaded only when the slider is used)
  privacy.html        what stays on the phone and what the app asks NOAA, NWS and GitHub for
  data/spots.json     public fishing spots and harbors
server/               the crew server: a Cloudflare Worker (scb-api.socalbight.workers.dev) that keeps scrambled crew posts; deployed by .github/workflows/server.yml
pipeline/             NOAA download + temperature/chlorophyll model + currents (Python)
  fetch.py            downloads 9 NOAA ERDDAP files (two of them, NOAA-20/21 VIIRS, are optional extras)
  copernicus.py       the Met Office's OSTIA from E.U. Copernicus Marine: not used by the daily build any more (no stand-in products); kept for a manual test (python3 fetch.py --ostia-only)
  heads.py            the app's "Heads up" lines and the chart's "as of" time, from fetch.py's report and in/status.json
  big_model.py        sharp map + blend + buoy tuning, scored by hiding each buoy
  big_chl.py          chlorophyll (water color): Sentinel-3 OLCI, gaps filled from NOAA-20/21 VIIRS
  currents.py         HF-radar surface currents: newest 3 hours and 25-hour average, with speed and neighbor checks
  now.py              latest buoy readings, with range, spike, stuck-sensor and neighbor checks
  wind.py             NWS gridded forecast (NDFD) of wind, gusts, seas, rain chance and fog on a 1/8° grid, 5 days, packed one character per value
  bait.py             the bait barges' report (Everingham Bros. Bait Co.'s published sheet) into bait.json
  model_currents.py   NOAA WCOFS surface currents for the outer waters, regridded and scored against the radar, added to currents.json
  ndbc.py             backup buoy source: reads NDBC directly when NOAA's ERDDAP servers refuse the runner
  check.py            publish gate: a file that fails sanity checks is replaced by the last good copy
  static_layers.py    rebuilds structure.json (NOAA ENC Direct) and mpa.json (CDFW); run every few months
  rock.py             CDFW's hard/soft seafloor GeoTIFF (ds3091) into the rock tiles; run by hand (the map doesn't change)
  make_base.py        rebuilds the model's base grids (water mask, depth, distances, coastline, fathom lines) from NOAA's DEM when the chart box changes
  big_cfg.py          the chart box: 30.3–33.62°N, 119.6–115.8°W
  big_export.py, b_text.py, make_app_data.py
.github/workflows/daily.yml       rebuilds all data every 2 hours (tries hourly at :17, skips while the live data is under 100 minutes old), runs the publish gate, then publishes the app
.github/workflows/keepalive.yml   keeps the schedule running (GitHub pauses schedules after 60 days without commits)
.github/workflows/ios.yml         builds the iPhone app on a Mac runner and runs it on a simulated iPhone (screenshots under the run's Artifacts)
mobile/               the iPhone app: a Capacitor shell around web/ (see "iPhone app" below)
  capacitor.config.json, package.json, assets/ (icon, launch screen), scripts/ios-setup.sh, scripts/sim-shots.sh
tools/                headless-browser tests; make_app_icons.py redraws the iPhone icon and launch screen from web/icons/icon-512.png
```

## Go live on GitHub Pages (free)

1. Create a GitHub repository, for example `socal-fish-charts`, and upload this folder to it. Claude can push it for you once GitHub is connected to Claude.
2. In the repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions → Daily data and deploy → Run workflow**. (Until Pages is on, the workflow still rebuilds the data but skips publishing, with a note in the run summary.)

The app is then live at `https://<your-username>.github.io/socal-fish-charts/`. On an iPhone, open it in Safari and choose **Share → Add to Home Screen**. It then runs full screen like an app, with offline support.

The workflow rebuilds the data every 2 hours, around the clock. GitHub drops or delays some timed runs when it is busy, so the timer fires every hour and a quick first job skips the rebuild while the live data is under 100 minutes old: a dropped slot is caught up an hour later. NOAA's ERDDAP servers sometimes block the shared cloud addresses GitHub runs on, so the same data is asked for another way where one exists (buoys come straight from NDBC, every satellite feed is tried on each NOAA server that carries it), and a feed that still won't download falls back to its own last good copy with a Heads up in the app, never to a different product (see "When NOAA has a bad day"), and HF-radar currents come from whichever of CoastWatch ERDDAP or NDBC's THREDDS copy of the same grids has the newest hour (NDBC's 2 km grid often runs hours ahead). A server that refuses or stalls once is skipped for the rest of the run, so a block costs seconds instead of minutes. If a source is still down, or a new file fails the publish checks, it keeps the last good data, and the app's date stamp shows how old it is.

### Data quality

Every source passes NOAA's own quality control first, then the app's checks:

- **Satellite temperature:** only NOAA's top quality flag; speckles and cold cloud-edge pixels dropped; every build is scored against buoys it never saw.
- **Upwelling outlook:** the offshore push of the NWS forecast's next 3 days of wind at the San Clemente Basin buoy, with thresholds from a test on two years of buoys (`tools/upwelling_test.py`): over 3 days of strong NW wind the six nearshore buoys cooled 1.5°F on average (more than 1°F in 55% of cases), over mild wind about 0.5°F; the wind of the days before said nothing about the days after, so only the forecast is shown. Today shows it only for mild or strong upwelling wind; the Temps bar leads with a strong one.
- **Water color:** speckles and pixels touching cloud dropped. NOAA-20/21 VIIRS is shifted to Sentinel-3's level on spots both saw clear the same day (VIIRS reads about 1.1 and 1.5 times higher), and every build runs a hidden-look test: hide each clear Sentinel-3 day, rebuild the map from the other looks with and without VIIRS, and drop VIIRS if it makes the map more than 5% worse. In Nov–Dec 2026 it brought the map closer on 7 of 11 hidden days (worse on 1), even with VIIRS posting about 2 days after Sentinel-3.
- **GOES-West hourly temperature (tested, not used):** filling the satellite map's cloud gaps with GOES-West's night-time looks changed nothing in the hidden-buoy test over 30 days (Nov 6–Dec 5, 2026: 0.35°F typical miss with or without), so the build doesn't download it. The code stays in `big_model.py` behind `SFC_GOES=1` for a retest in May–August, when the marine layer hides far more water.
- **Buoys:** impossible values, one-reading spikes, stuck sensors and water temperatures far off their neighbors are dropped.
- **HF radar:** vectors over 1.2 m/s and vectors that disagree with their neighbors are dropped; cells need enough hours of data.
- **Live wind:** readings NWS quality control rejected or questioned, and NOAA pier readings flagged for limits or rate of change, are skipped.
- **Spots:** the named fathom spots were checked against NOAA's depth survey: each sits within about 1 nm of a charted peak whose top matches its name within a few percent.
- **Depth:** NOAA NCEI's depth mosaic already draws on the best surveys here: the Southern California Coastal Relief Model (v2, 1 arc-second) and the 1/3 arc-second (about 10 m) San Diego and Orange County coastal models, with ETOPO 2022 far out. NOAA's BlueTopo was checked and not added: little to gain over those in these waters.
- **Publish gate (`pipeline/check.py`):** checks ranges, coverage, accuracy and freshness before anything goes live.

The Today tab shows what the checks dropped in the latest update.

GitHub Pages on a free account needs a public repository. A private repository needs GitHub Pro, or another host such as Cloudflare Pages.

## Run it locally

```
cd web && python3 -m http.server 8000      # then open http://localhost:8000
cd pipeline && python3 currents.py         # optional: fetch currents into web/data/currents.json
cd pipeline && python3 now.py              # optional: fetch buoy readings into web/data/now.json
cd pipeline && python3 wind.py             # optional: the wind map's forecast into web/data/wind.json (16 NWS requests, about 20 s)
cd pipeline && python3 bait.py             # optional: the bait barges' report into web/data/bait.json
cd pipeline && python3 check.py --dry      # run the publish checks on web/data
```

Phone tests (headless Chrome, iPhone-sized screen; each takes the site's address, local or live):

```
python3 tools/test_privacy_audit.py http://127.0.0.1:8000/        # every request recorded: no spot or catch position leaves the phone
python3 tools/test_v063_seen_privacy.py http://127.0.0.1:8000/    # What you saw, conditions-only, two-tap export, tide privacy
python3 tools/test_v062_feedback_refresh.py http://127.0.0.1:8000/ # feedback (send, offline queue, share fallback), refresh, offline tides
python3 tools/test_v061_labels_other.py http://127.0.0.1:8000/index.html  # zoom labels, Other… fish, rockfish tip
python3 tools/test_high_spots.py http://127.0.0.1:8000/          # high-spot finder vs the named fathom spots, plus reef screenshots
python3 tools/test_native_sim.py http://127.0.0.1:8000/          # the iPhone app's paths with a stand-in for the native side: live data, offline tiles, saved copy, share sheet, location
python3 tools/test_sw_offline.py http://127.0.0.1:8000/          # website offline copy: marked when the network fails, never replaced by a server error; old relief tiles cleared
python3 tools/test_backup_roundtrip.py http://127.0.0.1:8000/    # moving to another phone or computer: back up on one, restore on a fresh one, nothing lost or doubled
python3 tools/test_plan_backup.py http://127.0.0.1:8000/        # the day's plan, backups to Drive/Files, the backup reminder
python3 tools/test_wind_bait.py http://127.0.0.1:8000/          # wind map: colors over water only, views, slider, play, tap strip; live bait in Today, on the map and in the plan
python3 tools/test_v073.py http://127.0.0.1:8000/               # clean Wind view: fishing layers step aside and come back, key and crosshair box, Back to now
python3 tools/test_v088.py http://127.0.0.1:8000/               # town and pier names: data file, zoom rules, no overlaps, Mexico, Layers switch
python3 tools/test_v092.py http://127.0.0.1:8000/               # crews: make, invite, join, hot bite, scrambled on the server, read, map, delete, wrong key, leave (stand-in server)
node tools/test_crew_server.mjs                                   # the crew server's own rules, without Cloudflare
python3 tools/test_v091.py http://127.0.0.1:8000/               # rock: tile list, coverage, tiles at zoom 12, key, taps on rock/sand/outside, offline saves
python3 tools/rock_test.py /tmp/ds3091/ds3091.tif                 # the test behind it: both rock maps against NOAA's charted bottom samples
python3 tools/test_v090.py http://127.0.0.1:8000/               # upwelling outlook: the index, levels, Pacific-time days, Today box, Temps bar line
python3 tools/upwelling_test.py                                   # the two-year buoy test behind the upwelling thresholds (downloads ~50 MB)
python3 tools/test_v089.py http://127.0.0.1:8000/               # VIIRS in the water color: level match, cloudy-morning days, Sentinel-3 wins where it saw, bad VIIRS dropped, the note
python3 tools/test_v087.py http://127.0.0.1:8000/               # whole map offline with a real service worker: size first, zoom plan, deep basin skipped, own cache, offline, stop, remove
python3 tools/test_v086.py http://127.0.0.1:8000/               # Navionics import: steps, several files, notes and dates, twice is safe, notes on tap and in exports, iPhone picker
python3 tools/test_v085.py http://127.0.0.1:8000/               # the view bars fold to one line, per view, across a reload; the ▾ never covers a button
python3 tools/test_v084.py http://127.0.0.1:8000/               # anchor watch with simulated GPS: card, circle, two fixes out to alarm, weak fixes ignored, quiet, reload, stop
python3 tools/test_v083.py http://127.0.0.1:8000/               # Ready for the boat with a real service worker: checklist, every layer, zooms, kept cache, served offline
python3 tools/test_v081.py http://127.0.0.1:8000/               # Send to plotter: one GPX (spots, routes, tracks in order) or KML; empty state
python3 tools/test_outage.py                                    # NOAA outage handling, offline: last good copies, unknown datasets, Heads up sentences, no product swaps
python3 tools/test_v080.py http://127.0.0.1:8000/               # the app's side: Heads up box and Temps bar line, the 24-hour age warning, nothing when all is fresh
python3 tools/test_v077.py http://127.0.0.1:8000/               # Bottom bar: map styles (Sharp, Depth colors), one-tap extras in step with Layers; Temps extras
python3 tools/test_v076.py http://127.0.0.1:8000/               # trip length, boat speed, run times, far spots on long runs, fathom depths, the 50 fm rule in the plan
python3 tools/test_v075.py http://127.0.0.1:8000/               # Plan for: day buttons, calendar, the wind map on that morning, dates past the forecast, rules by date
python3 tools/test_v074.py http://127.0.0.1:8000/               # current arrows button (every view, Wind's own switch), buoy labels beside temperature tags, button stack fits
python3 tools/test_v070.py http://127.0.0.1:8000/               # view buttons, quick tips once, folding key, color default (and gray users moved), satellite photos, model currents at the banks
```

## iPhone app

`mobile/` wraps the same `web/` folder in a native iPhone app with [Capacitor](https://capacitorjs.com) 9. No Mac is needed: GitHub's Mac runners build it.

- **Build and look at it:** Actions › *iPhone app build* › Run workflow (it also runs when `mobile/` or `web/native.js` changes). It builds for the iOS simulator, opens the app on a simulated iPhone and saves screenshots and the app's console log under the run's Artifacts. Free while the repository is public; a private repository spends Mac minutes 10 times faster.
- **What changes inside the app** (`web/native.js`; the website ignores it): there's no service worker on iPhone, so data comes from the live site (with the last good copy kept for no-signal days), map and depth tiles are kept as you look at them or tap *Save offline*, exports and shares open the iPhone share sheet, links open in an in-app browser, and marks, routes, tracks, the catch log and photos are also saved as files inside the app (iOS can clear an app's web storage when the phone is full; the files come back by themselves and ride along in the iPhone backup).
- **Location** goes through the iPhone's own location service (Capacitor's Geolocation plugin), because a web view's location request adds a second, odd-looking "localhost would like to use your location" prompt. **Apple's privacy manifest** (`mobile/assets/PrivacyInfo.xcprivacy`: no tracking; file dates and UserDefaults; feedback messages and an optional email) is copied in by `ios-setup.sh`; the App Store privacy answers must match it. Packages install with no install scripts, from `package-lock.json` once it's committed.
- **On a Mac** (optional): `cd mobile && npm install && npm run ios:add && npm run ios:open`. `ios/` is rebuilt each time by `npx cap add ios` + `scripts/ios-setup.sh` (name, permission messages, icon, launch screen, iPhone only, version from `web/app.js`); commit it once the app needs edits made in Xcode.
- **Placeholders to settle before the App Store:** the bundle ID `com.socalfishcharts.app` (pick it when registering the app under the LLC's Apple account; it can't change after the first upload) and the home-screen name "Fish Charts" (the App Store name is set separately).
- **Next:** TestFlight uploads from the same workflow (App Store Connect API key as repository secrets, after Apple Developer enrollment), then background track recording, alerts and a widget. Apple can reject apps that are just a website in a wrapper, so the native extras (offline packs, saved copy, share sheet, then tracks in the background, alerts, widget) are what make the case at review.

## Roadmap

1. **Beta (now).** The free link is out with fishing friends; the in-app feedback form collects bugs and ideas (connect it to an inbox with a Web3Forms key in `CFG.feedbackKey`).
2. **Before charging anyone.** Employer approval for the side business, an LLC, and the paid data moved behind a server (Cloudflare Worker + RevenueCat, so one subscription covers the web and the iPhone app). Today every data file is public on GitHub Pages, so a lock inside the app alone would be easy to get around; the repository should go private too.
   - **Hosting:** GitHub Pages' terms don't allow running a commercial service or SaaS on it, so the site and data move (Cloudflare Pages/R2 is the natural fit with the Worker). Put it on your own domain first: shared spot links and the iPhone app (`web/native.js` → `SITE`) then never change when the hosting does.
   - **Actions minutes:** the 2-hourly pipeline uses about 4,500 runner minutes a month (measured Dec 2026). Free and unlimited on a public repository; a private one on GitHub Free includes 2,000. Options: pay for the difference, keep the pipeline in a public repo that uploads to private storage, or run fewer builds overnight.
3. **iPhone app.** Groundwork done (see "iPhone app" above): the Capacitor shell builds and runs on a simulated iPhone, with offline tiles and a saved copy of personal data. Next: TestFlight, background track recording, alerts (for example "the 64°F break moved within 10 nm of Dana Point") and a home-screen widget.
4. **More verified public spots** and Mexican waters spots.
   - **Sync between devices (idea):** today data moves with a backup file (Mine › Back up everything, then Restore a backup on the other phone or computer). An opt-in sync would be encrypted on the phone with the user's own passphrase, so the server (and the developer) still can't read spots; a natural paid perk.
5. **Forecasts: tested, not shipped.** NOAA's West Coast forecast model (WCOFS, 72 hours) was scored against a month of buoys and radar (Nov 5–Dec 3, 2026): it didn't beat "same as today". Water temperature 1 day ahead: 0.60°F typical miss with the model's predicted change vs 0.37°F for today's reading. Current direction (uphill or downhill) 1 day ahead: today's radar right 89% of the time, the model 61%. So today's map and today's radar arrows are the best guess for tomorrow. `tools/check_wcofs_temps.py` and `tools/check_wcofs_currents.py` re-run the test; worth repeating in spring and summer upwelling.
6. **Subscriptions.**
   - Web checkout and in-app purchase through RevenueCat; `CFG.paywall` in `web/app.js` is the switch.
   - The free/paid split is still to be decided (one option: chart, bottom, tides, weather, spots and the catch log free; buoy-tuned temps, breaks, currents, water color and catch patterns paid).
7. **Own tiles.** Pre-render chart and relief tiles to a CDN, so the app is faster and puts less load on NOAA's servers.
8. **Rename to SCB · Southern California Bight.** The visible name first (header, page title, home-screen name, share texts, GPX creator, feedback subject, README); keep the internal IDs (`sfc.*` storage keys, the backup file's `app: "socal-fish-charts"`) so saved spots and old backups keep working. The web address changes only with the move to our own domain, so spot links people have shared don't break.
9. **Bennett's list:** private crews are live (v0.9.2; `server/` deploys to Cloudflare from `.github/workflows/server.yml` with the repository's Cloudflare secrets). Still to come: Claude-written next-day plans (the same server needs an Anthropic API key; a paid perk) and sync to the user's own Google Drive (needs a Google Cloud OAuth client).

## Data and credits

- **Charts, wrecks, rocks and bottom samples:** NOAA Office of Coast Survey (Chart Display Service, ENC Direct to GIS).
- **Marine protected areas and fishing blocks:** California Department of Fish and Wildlife (ds582, ds3204).
- **Relief, depth tools and tapped depths:** NOAA NCEI DEM Global Mosaic.
- **Sea surface temperature:** NOAA CoastWatch ACSPO L3S and NASA JPL MUR. No stand-in products: when one won't download, its own last good copy is used and the app says so.
- **Buoys:** NOAA NDBC and Scripps CDIP.
- **Surface currents:** NOAA/Scripps HF radar (IOOS HFRNet, SCCOOS), via NOAA CoastWatch ERDDAP or NOAA NDBC's THREDDS server.
- **Tides and pier wind:** NOAA CO-OPS.
- **Forecasts, marine warnings and island/airport wind:** National Weather Service (api.weather.gov).
- **Satellite photos:** USGS The National Map, USDA NAIP orthoimagery (public domain).
- **Currents past the radar:** NOAA CO-OPS West Coast Operational Forecast System (WCOFS), via NOAA's OPeNDAP server.
- **Upwelling outlook:** the same NWS NDFD wind forecast; tested against NOAA NDBC and Scripps CDIP buoys.
- **Wind map:** National Weather Service National Digital Forecast Database (NDFD), via digital.weather.gov; northern Baja's waters from NOAA's Ocean Prediction Center grids in the same database.
- **Live bait:** Everingham Bros. Bait Co.'s public bait report (baitbarge.com/bait-report). The app links to it and to their Instagram rather than copying posts.
- **Water color:** contains modified Copernicus Sentinel data (the app shows the current year); NOAA-20 and NOAA-21 VIIRS chlorophyll from NOAA CoastWatch (public domain).
- **Rock near shore:** California Department of Fish and Wildlife, Predicted Nearshore Benthic Substrates of California [ds3091] (CC BY 4.0), from the California Seafloor Mapping Program.
- **Map library:** Leaflet (BSD-2).

US government data is public domain. Copernicus data is free for commercial use with credit. The spot list is compiled from public fathom-spot lists. Private marks (a friend's plotter numbers, for example) don't belong in this public repository: save them as your own marks in the app, which stay on your phone. Fishing limits shown in the app come from CDFW's regulation summaries and change: check CDFW before keeping fish.
