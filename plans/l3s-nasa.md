# NASA's copy of the sharp map: what the coordinator applies

Requirement: the spec, "NASA's copy of the sharp map: the requirement". Code: `pipeline/l3s_nasa.py`, called by `fetch.py` only
after NOAA's sharp map fails, and only with `SFC_L3S_NASA=1`. Approved by Kyle Dec 22, 2026: check it, then add it switched off. These files were left alone on purpose.

1. `tools/suites.json`: add `test_l3s_nasa.py` (needs h5py, no browser) and `test_l3s_nasa_app.py` (browser) to the gate.
2. `.github/workflows/daily.yml`, step "Build the water data", `env:` add
   ```yaml
   SFC_L3S_NASA: ${{ vars.SFC_L3S_NASA || '0' }}   # "1": NASA's copy of the sharp map when NOAA's server fails (l3s_nasa.py)
   EARTHDATA_USERNAME: ${{ vars.SFC_L3S_NASA == '1' && secrets.EARTHDATA_USERNAME || '' }}
   EARTHDATA_PASSWORD: ${{ vars.SFC_L3S_NASA == '1' && secrets.EARTHDATA_PASSWORD || '' }}
   ```
   and put `env -u EARTHDATA_USERNAME -u EARTHDATA_PASSWORD` before `python3` for the scripts after fetch.py in that chain
   (fetch.py takes the login out of its own environment before it starts anything).
3. DONE Dec 22, 2026 (run 51230297730): the check on NASA's real files. Dec 16 to 19, all shared: same grid, same top-quality cells (about 35,000 a day), every temperature identical. It was a read-only workflow, since removed from this branch,
   that restores the `feeds-` cache (`actions/cache/restore@v5`, path `pipeline/in`), installs
   `numpy==2.5.3 pandas==3.0.5 h5py==3.16.0`, and runs in `pipeline/`, with the two Earthdata secrets,
   `python3 l3s_nasa.py --probe "$RUNNER_TEMP/l3s" in/m_l3s.csv`. It asks NASA for six days once, prints and uploads
   `summary.json` (upload that file alone), and exits 0 only when the shared days agree. The comparison needs a NOAA copy in the
   cache: the one of Dec 21 is dropped on Dec 24, about 8 AM Pacific, unless NOAA answers before then; after that, run it when
   NOAA is back.
4. The switch: repository variable `SFC_L3S_NASA` = `1`, Kyle's to set after this is merged. Turn it on only once the
   switched-off version is live and one full data build after it is normal. SFC_BLEND_FALLBACK must stay `1` with it (without it, a
   NASA copy dropped at 84 h can stop a build that would have kept NOAA's older one). Then read the next full build: the env line
   `SFC_L3S_NASA: 1`, and, if NOAA is still down, `via NASA` for m_l3s, the heads-up line and the map credit. Back out: set it to `0`.
5. One rule (Dec 22, after the sixth review): NASA's map is taken only when it has a day newer than the copy in hand, or that copy
   can't be used. A day NASA corrects later comes with the next newer day, usually within a day. Fetching corrections sooner caused a
   problem in nearly every review round, so that was taken out. In the same way, older days lost on the way (a slow or failing
   server) come with the next newer day: until then the map has fewer days behind it, never fewer than 3.
6. Chosen: when NASA's copy passes 84 h with nothing newer while NOAA answers with an even older day, the map goes to NOAA's day, with
   its own age warning. That is usually a day or so back, but as far back as NOAA is stuck. Keeping NASA's would leave an old map up
   with no age warning, and none at all once NOAA failed again.
7. NOAA's server answering with a newest day over 84 h old counts as failing too: NASA is asked, and taken only if it is newer.
   Without this, a stalled NOAA stopped NASA from ever being asked again.
