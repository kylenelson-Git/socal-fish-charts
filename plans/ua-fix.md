# ua-fix: every data request says who we are (Dec 15, 2026)

## The problem
- polite.UA (pipeline/polite.py) is our user agent: the app, its address and support@saltwaterdashboard.com.
- polite.install() puts it on every urllib request to a noaa.gov, weather.gov or nasa.gov host. Other hosts get whatever the
  script sends.
- wind.py's wave step asks PacIOOS (pae-paha.pacioos.hawaii.edu, NOAA's IOOS node for the Pacific) with the old
  "SoCalFishCharts/1.0" agent, by urllib and by curl. baja.py asks HYCOM the same way. Several scripts still hold old agent
  strings that install() only happens to replace.
- MUR blend builds (2 of the last 10) got HTTP 403 from coastwatch.pfeg.noaa.gov on every request. ERDDAP's documentation says a
  blacklisted address gets 403. fetch.py marks the host dead on the first 403 and never asks again that build.

## The rule
- Every script the live build runs sends polite.UA to every data provider, whatever the host: NOAA (CoastWatch, NDBC, CO-OPS,
  NCEI), the Weather Service, NASA, CDIP, PacIOOS and HYCOM. That covers urllib, pace.py's own opener and curl.
- No old agent strings in those scripts. Exceptions, named in the test: landings.py and bait.py (fishing report sites and a
  Google Sheet, not data providers; tools/test_v036.py pins their agent) and vendor_ocr.py (npm registry).
- OPeNDAP: the WCOFS files are read as OPeNDAP ASCII through urllib (model_currents.get), so the agent applies. No live script
  opens a remote file with netCDF4, xarray or pydap, which could not set it. The test checks both.
- fetch.py, HTTP 403 from an ERDDAP host: one more try at the same address after 20 seconds, once per host per build, only if
  the file's time budget leaves room. A second 403 marks the host dead as before. 429 and 5xx already get curl's one retry.

## Tests (tools/test_user_agent.py, gate list, args "none")
- Static: no old agent strings; no remote netCDF4/xarray/pydap; workflow curl calls to a provider carry -A.
- Live: urlopen, OpenerDirector.open and curl (subprocess.run) faked, no network. Each fetch function of each script is run;
  every request to a provider host must carry polite.UA with the support address. MUR, Aqua and every CoastWatch feed included.
- 403: one retry after 20 s, then the host is dead; no wait on a second feed; no retry on a 404.
