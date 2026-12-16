"""Model surface currents where the HF radar doesn't reach: Cortes and Tanner banks, the outer waters and northern Baja.

Source: NOAA's West Coast Operational Forecast System (WCOFS, a 4 km ocean model NOAA CO-OPS runs every day), its hourly surface
current (u_sur, v_sur), read through NOAA's OPeNDAP server and turned from the model's tilted grid to east/north. Regridded to a
regular 0.05 x 0.0625 degree grid over the whole map and added to currents.json as a grid marked "model". The app draws model
arrows only where neither radar grid has a reading, hollow, and says "model estimate" wherever it shows one.

Honesty check every run: where the radar does reach, the model's "now" and 24-hour currents are scored against the radar's on
what fishermen use, uphill or downhill (along the coast directly inshore of each cell, coastdir.py) where both run at least 3 cm/s. The app shows that score with
model arrows. (A month of tests in Dec 2026 also found the model's next-day forecast worse than today's radar, so the app shows
no current forecast at all; this only fills in today's picture where there's no measurement.)

"now" = mean of the model hours matching the radar's newest hours, as many as the radar averaged (1-3; or the last 3 hours when the
radar is old or missing), stamped nowHours; "day" = the last 24 hours, 3-hourly.
Runs after currents.py; if the model can't be read, currents.json is left as it is (the app then shows radar only).
"""
import concurrent.futures as cf, datetime as dt, json, math, os, re, sys, time, urllib.request, warnings
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np
from scipy.interpolate import griddata
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from currents import pack, OUT  # noqa: E402
import coastdir  # noqa: E402   (v0.36: up the coast, cell by cell)
import wcofs_cache  # noqa: E402   (Dec 15, 2026: each run's answers asked once, kept in pipeline/in/wcofs between builds)

BASE = "https://opendap.co-ops.nos.noaa.gov/thredds/dodsC/NOAA/WCOFS/MODELS"
E0, E1, X0, X1, ST = 172, 372, 194, 346, 2          # model cells covering the map (29.9-34.5 N, 120.8-115.4 W), every other one
LAT0, LON0, DLAT, DLON, NY, NX = 29.85, -120.85, 0.05, 0.0625, 95, 89   # to 34.55 N, 115.35 W (v0.18: the Santa Barbara Channel and San Miguel)
WEST = -118.3   # model arrows only out here: the outer waters and banks (Cortes, Tanner, the islands' far sides). Closer in, a check
                # on Dec 5, 2026 had the model matching the radar's uphill/downhill only 45% of the time, worse than a coin toss.
H = dt.timedelta(hours=1)


def get(u, tries=3):
    kept = wcofs_cache.read(u)   # the same address answered in an earlier build (a run's files don't change): the same bytes
    if kept is not None: return kept
    err = None
    for a in range(tries):
        try:
            with urllib.request.urlopen(u, timeout=120) as r: text = r.read().decode()
            wcofs_cache.write(u, text)   # (only OPeNDAP data is kept, never an error page)
            return text
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(3 * (a + 1))
    raise err


def blocks(text):   # OPeNDAP ASCII -> {variable: 2-D array}
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z_][\w.]*)\[\d+\]", line)
        if m: cur = m.group(1).split(".")[-1]; out.setdefault(cur, []); continue
        if cur and line.startswith("["): out[cur].append([float(v) for v in line.split(",")[1:]])
    return {k: np.array(v) for k, v in out.items() if v}


def latest_run(now):
    """The newest 03z run NOAA has, newest first. WCOFS runs once a day, so a run the cache already found (wcofs_cache) is the
    newest there can be until the next day's 03z: that build asks nothing. A newer run is still asked for every build until found."""
    kept = wcofs_cache.newest_run()
    for back in range(3):
        d = (now - dt.timedelta(days=back)).strftime("%Y%m%d")
        run_t = dt.datetime.strptime(d, "%Y%m%d").replace(hour=3, tzinfo=dt.timezone.utc)
        if run_t > now: continue
        if d == kept: return d, run_t
        try:
            get(f"{BASE}/{d[:4]}/{d[4:6]}/{d[6:]}/wcofs.t03z.{d}.2ds.f001.nc.das", tries=1); wcofs_cache.found(d); return d, run_t
        except Exception:  # noqa: BLE001
            continue
    raise RuntimeError("no WCOFS run in the last 3 days")


def fname(run, run_t, t):   # the file holding hour t: forecast f001-f072 after 03z, nowcast n001-n024 before
    r = round((t - run_t).total_seconds() / 3600)
    if 1 <= r <= 72: return f"wcofs.t03z.{run}.2ds.f{r:03d}.nc"
    if -23 <= r <= 0: return f"wcofs.t03z.{run}.2ds.n{24 + r:03d}.nc"
    return None


def sel(name, e1=E1, x1=X1): return f"{name}%5B0%5D%5B{E0}:{ST}:{e1}%5D%5B{X0}:{ST}:{x1}%5D"


def hour(run, fn):
    b = blocks(get(f"{BASE}/{run[:4]}/{run[4:6]}/{run[6:]}/{fn}.ascii?" + sel("u_sur", x1=X1 - 1) + "," + sel("v_sur", e1=E1 - 1)))
    u, v = b["u_sur"], b["v_sur"]
    n = min(u.shape[0], v.shape[0]), min(u.shape[1], v.shape[1]); u, v = u[:n[0], :n[1]], v[:n[0], :n[1]]
    u[np.abs(u) > 50] = np.nan; v[np.abs(v) > 50] = np.nan   # fill values on land
    return u, v


def mean_uv(run, files, grid):
    with cf.ThreadPoolExecutor(6) as ex: got = list(ex.map(lambda f: hour(run, f), files))
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # land cells are empty in every hour
        u = np.nanmean([g[0] for g in got], axis=0); v = np.nanmean([g[1] for g in got], axis=0)
    A = grid["angle"]; n = min(u.shape[0], A.shape[0]), min(u.shape[1], A.shape[1]); u, v, A = u[:n[0], :n[1]], v[:n[0], :n[1]], A[:n[0], :n[1]]
    return u * np.cos(A) - v * np.sin(A), u * np.sin(A) + v * np.cos(A), n   # grid axes -> east, north (m/s)


def regrid(ue, vn, n, grid):
    lat, lon, mask = grid["lat_rho"][:n[0], :n[1]], grid["lon_rho"][:n[0], :n[1]], grid["mask_rho"][:n[0], :n[1]]
    ok = (mask > .5) & np.isfinite(ue) & np.isfinite(vn)
    glat = LAT0 + DLAT * np.arange(NY); glon = LON0 + DLON * np.arange(NX); GX, GY = np.meshgrid(glon, glat)
    k = 111.0 * np.cos(np.radians(32.5))   # km per degree of longitude here
    src = np.c_[lon[ok] * k, lat[ok] * 111.0]; dst = np.c_[GX.ravel() * k, GY.ravel() * 111.0]
    U = griddata(src, ue[ok], dst, method="linear").reshape(NY, NX); V = griddata(src, vn[ok], dst, method="linear").reshape(NY, NX)
    far = cKDTree(src).query(dst)[0].reshape(NY, NX) > 6.5   # nothing from land or beyond the model's water
    U[far] = np.nan; V[far] = np.nan
    return U, V


def unpack(s):
    import base64
    return np.frombuffer(base64.b64decode(s.split(":", 1)[1]), dtype=np.int8).astype(float)


def score(radar, U, V, which, west=WEST):   # share of radar cells out past `west` where model and radar agree on uphill vs downhill
    agree = n = 0
    for g in radar:
        ru, rv = unpack(g["nu" if which == "now" else "du"]), unpack(g["nv" if which == "now" else "dv"])
        for k in np.where((ru != -128) & (rv != -128))[0]:
            j, i = divmod(int(k), g["nx"]); la, lo = g["lat0"] + j * g["dlat"], g["lon0"] + i * g["dlon"]
            if lo > west: continue
            jj, ii = round((la - LAT0) / DLAT), round((lo - LON0) / DLON)
            if not (0 <= jj < NY and 0 <= ii < NX) or not np.isfinite(U[jj, ii]): continue
            b = coastdir.bearing(la, lo)
            if b is None: continue   # past the coast line's ends: no uphill or downhill to score
            up = math.radians(b); a_r = (ru[k] * np.sin(up) + rv[k] * np.cos(up)) / 100; a_m = U[jj, ii] * np.sin(up) + V[jj, ii] * np.cos(up)
            if abs(a_r) < .03 or abs(a_m) < .03: continue
            n += 1; agree += (a_r > 0) == (a_m > 0)
    return (round(agree / n, 2) if n else None), n


def qc(radar, rend, su, sv, du, dv):
    """The honesty check, each side at the radar's own hours (Dec 15 review). A radar grid kept from the last run ("reused") is a
    stale picture, so it isn't scored at all. "now" is scored only against grids whose newest hour is rend, with the model at those
    same hours (su, sv; None when the model doesn't have them); otherwise it's left blank (None), and a blank "now" can't swap the
    model's now for its 24-hour mean. su is made over the 6 km grid's "now" window (radar_hour, now_hours), so a grid is scored for
    "now" only when its window is that one: same start, end and hours (Dec 16 review: a 1-hour 2 km window ending the same hour
    is a different picture, and scoring it against a 3-hour field once swapped the map to the daily mean)."""
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
    fresh = [g for g in radar if current(g)]
    g6 = next((g for g in fresh if g.get("name") == "6 km"), None)
    window = lambda g: (g.get("nowEnd"), g.get("nowHours", 3), g.get("nowStart"))
    at = [g for g in fresh if rend is not None and g6 is not None and g.get("nowEnd") == stamp(rend) and window(g) == window(g6)]
    if su is None or not at: (agN, nN), (inN, inC), (agDN, nDN) = (None, 0), (None, 0), (None, 0)
    else: (agN, nN), (inN, inC), (agDN, nDN) = score(at, su, sv, "now"), score(at, su, sv, "now", west=180), score(at, du, dv, "now")
    agD, nD = score(fresh, du, dv, "day") if fresh else (None, 0)
    # Some days the model's latest hours get the direction wrong (a coin flip against the radar) while its 24-hour average still
    # holds. Then "now" out past the radar shows that average instead: whichever of the two matched the radar's latest hours
    # better, by at least 10 points, on 30 or more cells.
    day_now = bool(agN is not None and agDN is not None and nDN >= 30 and agDN >= agN + .1)
    return {"agreeNow": agDN if day_now else agN, "nNow": nDN if day_now else nN, "agreeDay": agD, "nDay": nD, "agreeAll": inN, "nAll": inC,
            "modelNow": agN, "dayVsNow": agDN, "dayNow": day_now}


def current(g):
    """A radar grid that is the radar's newest picture: downloaded this run, or kept from the live site because this run's download
    was older ("keptNewer", currents.keep_newer). A grid kept only because its download failed ("reused") is a stale picture."""
    return not g.get("reused") or bool(g.get("keptNewer"))


def radar_hour(radar, now):
    """(g6, rend, end): the 6 km grid currents.json publishes after its per-grid hour check, its newest hour, and the hour the model's
    "now" ends at (rend when within 6 hours, else the current hour). Dec 16, 2026: read after currents.py has kept a newer live grid
    over an older download, so the model follows the kept hour, never a regressed one (plans/radar-hour-regress.md)."""
    g6 = next((g for g in radar if g.get("name") == "6 km" and current(g)), None)
    rend = dt.datetime.fromisoformat(g6["nowEnd"].replace("Z", "+00:00")) if g6 else None   # the radar's newest hour
    end = rend if rend and (now - rend).total_seconds() <= 6 * 3600 else now.replace(minute=0, second=0, microsecond=0)
    return g6, rend, end


def now_hours(g6, rend, end):
    """How many hours the model's "now" averages: as many as the fresh 6 km radar's "now" did (its nowHours, 1-3) when the model's "now"
    ends at the radar's hour, so the check compares like with like; otherwise (no fresh radar, an old radar, or an older currents.json
    without nowHours) 3."""
    h = (g6 or {}).get("nowHours", 3) if rend is not None and rend == end else 3
    return h if h in (1, 2, 3) else 3


def main():
    if not os.path.exists(OUT): print("model currents: no currents.json this run, skipping"); return
    cur = json.load(open(OUT)); radar = [g for g in cur.get("grids", []) if not g.get("model")]
    now = dt.datetime.now(dt.timezone.utc)
    try:
        run, run_t = latest_run(now)
        g6, rend, end = radar_hour(radar, now)
        nh = now_hours(g6, rend, rend)   # (the radar's own window, for the check)
        now_files = [fname(run, run_t, end - k * H) for k in range(now_hours(g6, rend, end))]
        day_files = [fname(run, run_t, end - k * 3 * H) for k in range(9)]
        if any(f is None for f in now_files) or sum(f is not None for f in day_files) < 6: raise RuntimeError(f"run {run} doesn't cover {end:%Y-%m-%d %H}Z")
        day_files = [f for f in day_files if f]
        dd = f"{BASE}/{run[:4]}/{run[4:6]}/{run[6:]}/{fname(run, run_t, run_t + H)}.ascii?"   # the grid (the same in every file of a run) from f001: one address a run, kept
        grid = {v: blocks(get(dd + f"{v}%5B{E0}:{ST}:{E1}%5D%5B{X0}:{ST}:{X1}%5D"))[v] for v in ("lat_rho", "lon_rho", "mask_rho", "angle")}
        nu, nv = regrid(*mean_uv(run, now_files, grid), grid)
        du, dv = regrid(*mean_uv(run, day_files, grid), grid)
        # the check against the radar uses the model at the radar's own hours, even when the map shows a later hour
        su = sv = None   # no fresh radar hour, or the model doesn't have it: "now" isn't scored (a reused grid's "now" is stale)
        if rend and rend == end: su, sv = nu, nv
        elif rend:
            sf = [fname(run, run_t, rend - k * H) for k in range(nh)]
            if all(sf): su, sv = regrid(*mean_uv(run, sf, grid), grid)
    except Exception as e:  # noqa: BLE001
        print(f"model currents: WCOFS unavailable ({e}); radar only this run"); return
    q = qc(radar, rend, su, sv, du, dv)
    agN, nN, agD, nD, inN, inCount, agDN, day_now = q["modelNow"], q["nNow"], q["agreeDay"], q["nDay"], q["agreeAll"], q["nAll"], q["dayVsNow"], q["dayNow"]
    if day_now: nu, nv = du, dv
    if su is None: print("model currents: no fresh radar hour to check 'now' against (radar kept from the last run, or the model lacks its hour); agreeNow left blank")
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
    g = {"name": "model", "model": True, "src": "NOAA WCOFS", "run": f"{run[:4]}-{run[4:6]}-{run[6:]}T03Z",
         "lat0": LAT0, "lon0": LON0, "dlat": DLAT, "dlon": DLON, "nx": NX, "ny": NY, "nu": pack(nu), "nv": pack(nv), "du": pack(du), "dv": pack(dv),
         "nowStart": stamp(end - (len(now_files) - 1) * H), "nowEnd": stamp(end), "nowHours": len(now_files), "dayStart": stamp(end - 24 * H), "dayEnd": stamp(end), "dayHours": len(day_files),
         "cellsNow": int(np.isfinite(nu).sum()), "cellsDay": int(np.isfinite(du).sum()), "west": WEST,
         "qc": {k: v for k, v in q.items() if k != "dayNow"}, **({"nowFrom": "day"} if day_now else {})}
    cur["grids"] = radar + [g]; cur["modelSource"] = "NOAA West Coast Operational Forecast System (WCOFS) via NOAA CO-OPS OPeNDAP"
    json.dump(cur, open(OUT, "w"), separators=(",", ":"))
    spd = np.hypot(nu, nv) * 1.94384
    if day_now: print(f"model currents: its latest hours matched the radar {agN}, its 24-hour average {agDN}: the map's 'now' out there uses the average")
    print(f"model currents: WCOFS run {run}, now = {len(now_files)} h to {stamp(end)}, {g['cellsNow']} cells; median {np.nanmedian(spd):.2f} kn, max {np.nanmax(spd):.2f} kn; "
          f"out past {WEST} W it matches the radar on uphill/downhill {agN} now ({nN} cells), {agD} over 24 h ({nD} cells); "
          f"everywhere {inN} ({inCount}); currents.json {os.path.getsize(OUT):,} bytes")
    for name, la, lo in (("Cortes Bank", 32.43, -119.12), ("Tanner Bank", 32.70, -119.13)):
        jj, ii = round((la - LAT0) / DLAT), round((lo - LON0) / DLON)
        print(f"  {name}: now {nu[jj, ii] * 1.94384:+.2f} E / {nv[jj, ii] * 1.94384:+.2f} N kn")


if __name__ == "__main__":
    main()
