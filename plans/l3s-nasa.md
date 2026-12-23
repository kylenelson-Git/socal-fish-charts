# NASA's copy of the sharp map: what the coordinator applies

Requirement: the spec, "NASA's copy of the sharp map: the requirement". Code: `pipeline/l3s_nasa.py`, called by `fetch.py` only
after NOAA's sharp map fails, and only with `SFC_L3S_NASA=1`. Not approved by Kyle yet. These files were left alone on purpose.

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
4. The switch: repository variable `SFC_L3S_NASA` = `1`, Kyle's to set after this is merged.
