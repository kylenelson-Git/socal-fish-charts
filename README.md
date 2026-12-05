# SoCal Fish Charts (beta)

A phone-first fishing chart for Southern California, from the Coronado Islands to Catalina and out to Tanner and Cortes Banks.

- **Chart:** NOAA's official nautical chart, with soundings in feet, contours, kelp, hazards and lights. It's rendered live by the NOAA Chart Display Service.
- **Gray bottom:** NOAA NCEI's high-resolution depth mosaic, drawn as gray shaded relief so reefs, ledges, canyons and sand flats stand out.
  - The chart is blended on top, so soundings and contours sit on the bottom texture.
  - Options are gray, dark gray (night) and color, with a contrast slider and a "chart on top" slider.
- **Temps:** buoy-tuned water temperature, rebuilt every day from NOAA CoastWatch, NASA JPL MUR and 12 NDBC/CDIP buoys. It includes temperature breaks, isotherms, fathom lines and water color (chlorophyll from Copernicus Sentinel-3).
- **Presets:**
  - Offshore temps
  - Halibut: high-contrast relief with the chart soundings over it
  - Rockfish: relief with the 50 fm line highlighted, plus the current CDFW rule note
  - Chart only
- **Tap anywhere** for:
  - position in degrees and minutes, with a copy button
  - NOAA depth at that exact point
  - water temperature and color
  - distance and bearing from Dana Point, Oceanside, Mission Bay or Point Loma
- **Other features:**
  - GPS position and speed
  - your own marks: press and hold, rename, export as GPX, copy
  - a spot list sorted by distance
  - "Save offline", which stores the map tiles for the area on screen for use with no signal

Not for navigation.

## Layout

```
web/                  the app (static files; works on any HTTPS host)
  index.html, app.css, app.js, sw.js (offline), manifest.webmanifest, icons/
  vendor/leaflet.*    map library, bundled so the app works offline
  data/app.json       today's water data (rebuilt daily)
  data/spots.json     public fishing spots and harbors
pipeline/             NOAA download + temperature/chlorophyll model (Python)
  fetch.py            downloads 7 NOAA ERDDAP files
  big_model.py        sharp map + blend + buoy tuning, scored by hiding each buoy
  big_chl.py          chlorophyll (water color)
  big_export.py, b_text.py, make_app_data.py
.github/workflows/daily.yml   runs the pipeline every day at 12:34 PM PST and publishes the app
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
```

## Roadmap

1. **Beta.** Share the free link with a few fishing friends and gather feedback.
2. **Subscriptions.**
   - Add sign-in and Stripe checkout.
   - Free tier: the chart, gray bottom and yesterday's temps.
   - Pro tier: today's temps, water color, breaks and offline areas.
   - `CFG.paywall` in `web/app.js` is the switch.
3. **Own tiles.** Pre-render the chart and relief tiles to a CDN, so the app is faster, stays offline-friendly, and puts less load on NOAA's servers. Add a depth-highlight band (for example, shade only 30–80 ft), client-side relief lighting and finer contours.
4. **App Store.** Wrap the same app with Capacitor. Add background GPS tracks and alerts. Bill subscriptions through Apple's In-App Purchase, or link out to the web where allowed.

## Data and credits

- **Charts:** NOAA Office of Coast Survey, NOAA Chart Display Service.
- **Relief and tapped depths:** NOAA NCEI DEM Global Mosaic.
- **Sea surface temperature:** NOAA CoastWatch ACSPO L3S and NASA JPL MUR.
- **Buoys:** NOAA NDBC and Scripps CDIP.
- **Water color:** contains modified Copernicus Sentinel data 2026.
- **Map library:** Leaflet (BSD-2).

US government data is public domain. Copernicus data is free for commercial use with credit. The spot list is compiled from public fathom-spot lists. Private marks (a friend's plotter numbers, for example) don't belong in this public repository: save them as your own marks in the app, which stay on your phone.
