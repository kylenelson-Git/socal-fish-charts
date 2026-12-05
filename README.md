# SoCal Fish Charts (beta)

A phone-first fishing chart for Southern California, from the Coronado Islands to Catalina and out to Tanner and Cortes Banks.

- **Chart:** NOAA's official nautical chart, with soundings in feet, contours, kelp, hazards and lights. It's rendered live by the NOAA Chart Display Service.
- **Gray bottom:** NOAA NCEI's high-resolution depth mosaic, drawn as gray shaded relief so reefs, ledges, canyons and sand flats stand out.
  - The chart is blended on top, so soundings and contours sit on the bottom texture.
  - Options are gray, dark gray (night) and color, with a contrast slider and a "chart on top" slider.
- **Navionics-style depth tools**, computed in the browser from NOAA's depth survey:
  - **Depth highlight:** shade just your range (for example 20–80 ft), in green.
  - **Shallow-water warning:** shade anything shallower than a depth you pick, in red.
  - **Fine contours** every 5, 10 or 20 ft or 5 or 10 fm, with depth labels. "Auto" gets finer as you zoom in.
  - **Crosshair:** live depth, water temperature, current and position under the center of the screen.
- **Target species presets:** yellowtail, white seabass, calico bass, sand bass, halibut, sheephead and rockfish. Each sets a depth band and shows fishing tips with the current CDFW limits.
- **Temps:** buoy-tuned water temperature, rebuilt every day from NOAA CoastWatch, NASA JPL MUR and 12 NDBC/CDIP buoys. It includes temperature breaks, isotherms, fathom lines and water color (chlorophyll from Copernicus Sentinel-3).
- **Current:** measured surface current from NOAA/Scripps HF radar, refreshed every 3 hours.
  - Arrows on the map show the last 3 hours or the 24-hour average.
  - Every tap says whether the current runs **uphill** (up the coast toward LA) or **downhill** (toward Mexico), with speed and direction.
- **Tides, sun and moon** for the chosen harbor: NOAA tide predictions with a curve, first light, sunrise, sunset and moon phase.
- **Tap anywhere** for:
  - position in degrees and minutes, with a copy button
  - NOAA depth at that exact point
  - current, water temperature and water color
  - distance and bearing from Dana Point, Oceanside, Mission Bay or Point Loma
- **Navigation-style tools:**
  - **Route and ruler:** tap out a run to get each leg's distance and bearing, the total and the run time at your speed. Save routes and export them as GPX.
  - **Track recording:** logs a drift or a run with distance, time and speed, and exports GPX. It records while the app is open on screen; background recording comes with the iPhone app.
  - **Marks** with icons (fish, reef, wreck, kelp, bait, hazard). Press and hold to drop one. Rename, export as GPX, copy.
  - GPS position and speed, a spot list sorted by distance, and "Save offline" for the map and depth tiles of the area on screen.

Not for navigation.

## Layout

```
web/                  the app (static files; works on any HTTPS host)
  index.html, app.css, app.js, sw.js (offline), manifest.webmanifest, icons/
  depth.js            reads NOAA depth tiles (16-bit TIFF, LZW) and traces contours: no libraries
  vendor/leaflet.*    map library, bundled so the app works offline
  data/app.json       today's water data (rebuilt daily, committed)
  data/currents.json  HF-radar currents (rebuilt every 3 hours, published with the site, not committed)
  data/spots.json     public fishing spots and harbors
pipeline/             NOAA download + temperature/chlorophyll model + currents (Python)
  fetch.py            downloads 7 NOAA ERDDAP files
  big_model.py        sharp map + blend + buoy tuning, scored by hiding each buoy
  big_chl.py          chlorophyll (water color)
  currents.py         HF-radar surface currents: newest 3 hours and 25-hour average
  big_export.py, b_text.py, make_app_data.py
.github/workflows/daily.yml   data every day at 12:34 PM PST, currents every 3 hours, then publishes the app
tools/                headless-browser tests
```

## Go live on GitHub Pages (free)

1. Create a GitHub repository, for example `socal-fish-charts`, and upload this folder to it. Claude can push it for you once GitHub is connected to Claude.
2. In the repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions → Daily data and deploy → Run workflow**. (Until Pages is on, the workflow still rebuilds the data but skips publishing, with a note in the run summary.)

The app is then live at `https://<your-username>.github.io/socal-fish-charts/`. On an iPhone, open it in Safari and choose **Share → Add to Home Screen**. It then runs full screen like an app, with offline support.

The workflow rebuilds the data every day. If NOAA is down, it publishes the last good data, and the app's date stamp shows how old it is.

GitHub Pages on a free account needs a public repository. A private repository needs GitHub Pro, or another host such as Cloudflare Pages.

## Run it locally

```
cd web && python3 -m http.server 8000      # then open http://localhost:8000
cd pipeline && python3 currents.py         # optional: fetch currents into web/data/currents.json
```

## Roadmap

1. **Beta.** Share the free link with a few fishing friends and gather feedback.
2. **iPhone app.** Wrap the same app with Capacitor. Add background track recording, alerts (for example "the 64°F break moved within 10 nm of Dana Point") and a home-screen widget.
3. **Current forecasts.** Add NOAA's West Coast ocean forecast model (72 hours) next to the measured radar current.
4. **Subscriptions.**
   - Add sign-in and Stripe checkout on the web, and in-app purchase in the iPhone app.
   - Free tier: the chart, gray bottom and yesterday's temps.
   - Pro tier: today's temps, depth tools, current, water color, breaks and offline areas.
   - `CFG.paywall` in `web/app.js` is the switch.
5. **Own tiles.** Pre-render chart and relief tiles to a CDN, so the app is faster and puts less load on NOAA's servers.

## Data and credits

- **Charts:** NOAA Office of Coast Survey, NOAA Chart Display Service.
- **Relief, depth tools and tapped depths:** NOAA NCEI DEM Global Mosaic.
- **Sea surface temperature:** NOAA CoastWatch ACSPO L3S and NASA JPL MUR.
- **Buoys:** NOAA NDBC and Scripps CDIP.
- **Surface currents:** NOAA/Scripps HF radar (IOOS HFRNet, SCCOOS), via NOAA CoastWatch ERDDAP.
- **Tides:** NOAA CO-OPS tide predictions.
- **Water color:** contains modified Copernicus Sentinel data 2026.
- **Map library:** Leaflet (BSD-2).

US government data is public domain. Copernicus data is free for commercial use with credit. The spot list is compiled from public fathom-spot lists. Private marks (a friend's plotter numbers, for example) don't belong in this public repository: save them as your own marks in the app, which stay on your phone. Fishing limits shown in the app come from CDFW's regulation summaries and change: check CDFW before keeping fish.
