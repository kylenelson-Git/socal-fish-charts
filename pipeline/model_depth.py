"""Currents below the surface: 50, 100 and 200 ft, from NOAA's West Coast ocean model (WCOFS), added to currents.json.

Nothing measures the current at depth here day to day (the HF radar sees only the top meter or so), so these are model
estimates, and the app says so wherever it shows them. What can be checked is the same model at the surface against the radar:
model_currents.py scores that every run (uphill vs downhill), and the app quotes the score next to the depth arrows.

Source: WCOFS's "regular grid" files (NOAA CO-OPS OPeNDAP): the model's currents already put on fixed depths (0, 1, 2, ... 15,
20, 25, 30, ... 60 m) on a 0.04 degree grid, every 3 hours (nowcast for the day before the 03z run, forecast after it).
"now" = the 3-hourly field nearest the radar's newest hour (or now); "day" = the eight fields over the last 24 hours, which
averages out the tide. Regridded to the surface model's grid (0.05 x 0.0625 degrees), and left empty where the bottom is
shallower than the depth (the model's own bottom, and the app checks its own depth map too).

Runs after model_currents.py. If WCOFS can't be read, currents.json keeps no depth grids this run (the app then shows the
surface only).
"""
import concurrent.futures as cf, datetime as dt, json, os, sys, warnings
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from currents import pack, OUT  # noqa: E402
from model_currents import BASE, LAT0, LON0, DLAT, DLON, NY, NX, H, get, latest_run, radar_hour  # noqa: E402

DEPTHS = [(50, 15.0), (100, 30.0), (200, 60.0)]   # feet shown, model depth used (m): 15 m = 49 ft, 30 m = 98 ft, 60 m = 197 ft
LEVELS = [0.0, 1.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 60.0]   # the file's first 17 depths (m)
J0, J1, I0, I1 = 282, 405, 612, 755     # rows/columns of the 0.04 degree grid around the map (29.7-34.6 N, 120.9-115.2 W; v0.18 wider)
GLAT0, GLON0, GSTEP = 18.42, -145.38, 0.04


def rfname(run, run_t, t):   # the 3-hourly regular-grid file valid at time t: nowcast n003-n024 before 03z, forecast f003-f072 after
    r = round((t - run_t).total_seconds() / 3600)
    if r % 3: return None
    if 3 <= r <= 72: return f"wcofs.t03z.{run}.regulargrid.f{r:03d}.nc"
    if -21 <= r <= 0: return f"wcofs.t03z.{run}.regulargrid.n{24 + r:03d}.nc"
    return None


def fetch_one(run, fn, var, k):   # one variable at one depth level over the region (a DAP request can't ask for one variable twice)
    t = get(f"{BASE}/{run[:4]}/{run[4:6]}/{run[6:]}/{fn}.ascii?{var}%5B0%5D%5B{k}%5D%5B{J0}:1:{J1}%5D%5B{I0}:1:{I1}%5D")
    rows = [[float(v) for v in line.split(",")[1:]] for line in t.splitlines() if line.startswith("[")]
    a = np.array(rows, float)
    if a.shape != (J1 - J0 + 1, I1 - I0 + 1): raise RuntimeError(f"{fn} {var}: shape {a.shape}")
    return a


def fetch(run, fn):
    """u and v (m/s) at the three depths on the region's rows and columns: {depth_m: (u, v)}."""
    jobs = [(dm, var, LEVELS.index(dm)) for _, dm in DEPTHS for var in ("u_eastward", "v_northward")]
    with cf.ThreadPoolExecutor(6) as ex: got = list(ex.map(lambda j: fetch_one(run, fn, j[1], j[2]), jobs))
    out = {}
    for n, (_, dm) in enumerate(DEPTHS):
        u, v = got[2 * n], got[2 * n + 1]; bad = ~np.isfinite(u) | ~np.isfinite(v) | (np.abs(u) > 5) | (np.abs(v) > 5)   # fill values: below the bottom and on land
        u[bad] = np.nan; v[bad] = np.nan; out[dm] = (u, v)
    return out


def mean_fields(run, files):
    with cf.ThreadPoolExecutor(3) as ex: got = list(ex.map(lambda f: fetch(run, f), files))
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # cells below the bottom are empty in every field
        for _, dm in DEPTHS: out[dm] = (np.nanmean([g[dm][0] for g in got], axis=0), np.nanmean([g[dm][1] for g in got], axis=0))
    return out


def regrid(a):   # bilinear from the 0.04 degree grid to the app's model grid; empty if any corner is empty
    glat = LAT0 + DLAT * np.arange(NY); glon = LON0 + DLON * np.arange(NX)
    fy = (glat - (GLAT0 + J0 * GSTEP)) / GSTEP; fx = (glon - (GLON0 + I0 * GSTEP)) / GSTEP
    j = np.clip(np.floor(fy).astype(int), 0, a.shape[0] - 2); i = np.clip(np.floor(fx).astype(int), 0, a.shape[1] - 2); ty = (fy - j)[:, None]; tx = (fx - i)[None, :]
    J, I = np.meshgrid(j, i, indexing="ij")
    return (a[J, I] * (1 - tx) + a[J, I + 1] * tx) * (1 - ty) + (a[J + 1, I] * (1 - tx) + a[J + 1, I + 1] * tx) * ty


def depth_hour(grids, now):
    """The hour the depth "now" is for: the surface model's published nowEnd when this run made one (model_currents.py runs just
    before, so the two steps can't land either side of radar_hour's 6-hour cutoff and show different hours; Dec 16 review), else
    the same rule the surface step uses (radar_hour)."""
    surf = next((g for g in grids if g.get("model") and not g.get("depthFt") and g.get("nowEnd")), None)
    if surf:
        try: return dt.datetime.fromisoformat(surf["nowEnd"].replace("Z", "+00:00"))
        except ValueError: pass
    return radar_hour([g for g in grids if not g.get("model")], now)[2]   # (the 6 km hour after currents.py's check)


def main():
    if not os.path.exists(OUT): print("depth currents: no currents.json this run, skipping"); return
    cur = json.load(open(OUT)); grids = [g for g in cur.get("grids", []) if not g.get("depthFt")]
    surf = next((g for g in grids if g.get("model")), None)
    now = dt.datetime.now(dt.timezone.utc)
    try:
        run, run_t = latest_run(now)
        end = depth_hour(grids, now)
        e3 = end.replace(hour=end.hour - end.hour % 3)   # the 3-hourly field at or just before that hour
        now_file = rfname(run, run_t, e3) or rfname(run, run_t, e3 + 3 * H)
        day_files = [f for f in (rfname(run, run_t, e3 - k * 3 * H) for k in range(8)) if f]
        if not now_file or len(day_files) < 6: raise RuntimeError(f"run {run} doesn't cover {e3:%Y-%m-%d %H}Z")
        nowf = mean_fields(run, [now_file]); dayf = mean_fields(run, day_files)
    except Exception as e:  # noqa: BLE001
        cur["grids"] = grids; json.dump(cur, open(OUT, "w"), separators=(",", ":"))
        print(f"depth currents: WCOFS unavailable ({e}); surface only this run"); return
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
    out = []
    for ft, dm in DEPTHS:
        nu, nv = (regrid(x) for x in nowf[dm]); du, dv = (regrid(x) for x in dayf[dm])
        out.append({"name": f"model {ft} ft", "model": True, "depthFt": ft, "depthM": dm, "src": "NOAA WCOFS", "run": f"{run[:4]}-{run[4:6]}-{run[6:]}T03Z",
                    "lat0": LAT0, "lon0": LON0, "dlat": DLAT, "dlon": DLON, "nx": NX, "ny": NY, "nu": pack(nu), "nv": pack(nv), "du": pack(du), "dv": pack(dv),
                    "nowEnd": stamp(e3), "nowHours": 1, "dayStart": stamp(e3 - 24 * H), "dayEnd": stamp(e3), "dayHours": len(day_files) * 3,
                    "cellsNow": int(np.isfinite(nu).sum()), "cellsDay": int(np.isfinite(du).sum())})
        sp = np.hypot(nu, nv) * 1.94384
        print(f"depth currents: {ft} ft ({dm:g} m), {out[-1]['cellsNow']} cells; median {np.nanmedian(sp):.2f} kn, max {np.nanmax(sp):.2f} kn")
    cur["grids"] = grids + out; json.dump(cur, open(OUT, "w"), separators=(",", ":"))
    for name, la, lo in (("9 Mile Bank", 32.62, -117.40), ("the 209", 33.095, -117.872), ("Cortes Bank", 32.43, -119.12)):
        jj, ii = round((la - LAT0) / DLAT), round((lo - LON0) / DLON)
        s = []
        for g, (ft, dm) in zip(out, DEPTHS):
            u = regrid(nowf[dm][0])[jj, ii]; v = regrid(nowf[dm][1])[jj, ii]
            s.append(f"{ft} ft {np.hypot(u, v) * 1.94384:.2f} kn toward {(np.degrees(np.arctan2(u, v)) + 360) % 360:.0f}" if np.isfinite(u) else f"{ft} ft —")
        print(f"  {name}: " + "; ".join(s))
    print(f"currents.json {os.path.getsize(OUT):,} bytes" + (f"; surface model vs radar (everywhere it reaches): {surf['qc'].get('agreeAll')}" if surf and surf.get("qc") else ""))


if __name__ == "__main__":
    main()
