"""Baja: water temperature and currents from the border down past Cabo (web/data/baja.json). The wind and seas for Baja ride in
wind.json ("far"), from the same NWS service as the rest (wind.py).

Water temperature: NASA JPL's MUR SST (Multi-scale Ultra-high Resolution), the gap-free daily satellite blend, read from NOAA
CoastWatch's ERDDAP, every third 0.01-degree pixel (0.03 deg, about 3 km) over 21.9-31.95 N, 118.8-108.9 W: Guadalupe, Cedros,
Turtle Bay, Abreojos, Mag Bay, the outer banks, Cabo, the Gordo Banks, the East Cape and the whole Sea of Cortez up to San
Felipe (on the Pacific side north of 30.3 N the app shows the main chart instead). No buoy reports water temperature down
there, so nothing checks it the way buoys check the main chart: the app says so. If MUR can't be read, NOAA's Geo-Polar blended
SST (0.05 deg, CoastWatch) stands in, and the app names it. Breaks: where the temperature changes fastest, outlined like the main
chart's; degree lines every 1 F. The land is MUR's own mask as polygons (baja_land.json, made once by tools/make_baja_land.py).

Currents: the U.S. Navy's global ocean model (ESPC-D-V02: HYCOM 1/12 deg, from hycom.org; DoD Distribution A, public release),
surface, every 3 hours, averaged over 25 hours to show the drift a boat feels over a day (the daily wind swing and any tide
averaged out), now and every 6 hours to 72 hours ahead, on a 0.08 x 0.16 deg grid. No HF radar reaches Baja, so the model's
uphill/downhill is scored every run against the radar off Southern California, over the same 25 hours, and the app shows that
score with the arrows. Nothing better exists down there; the app calls it a model everywhere it shows it.

Either half can fail on its own: whatever couldn't be built this run is taken from the live site's copy as long as it's young
enough (temps 3 days, currents 2 days), so one slow server never blanks Baja. Each half has its own time limit (150 and 200 s).
Both sources change once a day, so a young enough live copy is reused as is (see main): most runs ask nothing of either server.

    python3 baja.py                  # after currents.py (it scores the model against this run's radar)
    BAJA_FORCE=1 python3 baja.py     # read both again even if the live copy is young
"""
import base64, datetime as dt, io, json, math, os, re, sys, threading, time, urllib.parse, urllib.request, warnings
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.io import netcdf_file
from scipy.ndimage import gaussian_filter, distance_transform_edt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "web", "data", "baja.json")
CUR = os.path.join(HERE, "..", "web", "data", "currents.json")
APP = os.environ.get("BAJA_APP") or os.path.join(HERE, "..", "web", "data", "app.json")   # the main chart, built earlier in the same run
LAND = os.path.join(HERE, "baja_land.json")
BOX = (21.9, 31.95, -118.8, -108.9)   # lat0, lat1, lon0, lon1: to the top of the Sea of Cortez (the Pacific side north of 30.3 is the main chart's)
ERD = {"pfeg": "https://coastwatch.pfeg.noaa.gov/erddap", "upwell": "https://upwell.pfeg.noaa.gov/erddap", "cw": "https://coastwatch.noaa.gov/erddap"}
HYCOM = "https://ncss.hycom.org/thredds/ncss/FMRC_ESPC-D-V02_uv3z/FMRC_ESPC-D-V02_uv3z_best.ncd"
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
import coastdir  # noqa: E402   (v0.36: up the coast, cell by cell; none south of the chart, 30.3 N)
from check import baja_frame_errors
H = 3600


def get(u, timeout=180, tries=2):
    err = None
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(4 * (a + 1))
    raise err


def nc(raw):
    with netcdf_file(io.BytesIO(raw), mmap=False) as f:
        return {k: (np.array(v[:]), {a: getattr(v, a) for a in ("units", "_FillValue", "scale_factor", "add_offset") if hasattr(v, a)}) for k, v in f.variables.items()}


# ---------- water temperature ----------
KX = lambda lat: 60 * math.cos(math.radians(lat))   # nautical miles per degree of longitude


IN = os.path.join(HERE, "in", "baja_mur.npz")   # NASA's own copy of MUR's newest day, left there by fetch.py (baja_nasa.py)
NASA_ON = lambda: os.environ.get("SFC_BAJA_NASA", "0").strip() == "1"
clock = lambda: dt.datetime.now(dt.timezone.utc)
GEO_S = 60                    # seconds for Geo-Polar while a copy is in hand: temps_part has 150 in all, and the copy must still be drawn
OLD_DAY_H, GONE_H = 74, 74.5   # hours since the map's own day, 09:00 UTC: past the first (NASA over a day behind) Geo-Polar may replace it, past the second check.py is about to refuse it (75)
STAND_IN_H, KEEP_H = 48, 72   # hours since NASA's copy was downloaded: from the first on Geo-Polar may replace it, past the second it isn't shown

def nasa_copy():
    """(lat, lon, F, source, day), and whether it is fresh: under STAND_IN_H since its download and OLD_DAY_H since its day. (None, False) without one we may show."""
    import baja_nasa
    c = baja_nasa.load(IN)
    if not c: return None, False
    now = clock(); day_h = (now - dt.datetime.fromisoformat(c["day"] + "T09:00:00+00:00")).total_seconds() / H
    age = (now - dt.datetime.strptime(c["got"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / H
    return ((c["lat"], c["lon"], c["F"], "NASA JPL MUR SST", c["day"]), age <= STAND_IN_H and day_h <= OLD_DAY_H) if age <= KEEP_H and day_h <= GONE_H else (None, False)

def sst_nasa():
    """With SFC_BAJA_NASA=1: the copy fetch.py left here. NOAA's Geo-Polar only when that is missing or getting old, and only for a newer day. Never the West Coast server."""
    c, fresh = nasa_copy()
    if fresh: print(f"temps: {c[3]} from NASA for {c[4]}"); return c
    if not c: return sst(mur=False)
    try: g = timed(lambda: sst(mur=False), GEO_S)
    except Exception as e: print(f"temps: the stand-in didn't come ({str(e)[:120]}); NASA's copy for {c[4]} stays"); return c  # noqa: BLE001
    return g if g[4] > c[4] else c

def sst(mur=True):
    """(lat[ny], lon[nx], F[ny, nx], source, day) on the 0.03-deg grid. MUR first, else NOAA Geo-Polar (regridded)."""
    la0, la1, lo0, lo1 = BOX
    q = lambda v, st: f"{v}[(last)][({la0}):{st}:({la1})][({lo0}):{st}:({lo1})]"
    for name, ds, var, st, srv in (("NASA JPL MUR SST", "jplMURSST41", "analysed_sst", 3, ("pfeg", "upwell")),
                                   ("NOAA Geo-Polar blended SST", "noaacwBLENDEDsstDNDaily", "analysed_sst", 1, ("cw",)))[0 if mur else 1:]:
        for s in srv:
            try:
                d = nc(get(f"{ERD[s]}/griddap/{ds}.nc?" + urllib.parse.quote(q(var, st), safe="[]():,"), 240))
                lat, lon = d["latitude"][0].astype(float), d["longitude"][0].astype(float)
                a, at = d[var]; T = a[0].astype(float)
                if "_FillValue" in at: T[a[0] == at["_FillValue"]] = np.nan
                T[(T < -5) | (T > 40)] = np.nan
                if "K" in str(at.get("units", b"")) or np.nanmedian(T) > 200: T = T - 273.15
                day = dt.datetime.fromtimestamp(float(d["time"][0][0]), dt.timezone.utc).strftime("%Y-%m-%d")
                if lat[0] > lat[-1]: lat, T = lat[::-1], T[::-1]
                F = T * 9 / 5 + 32
                if st == 1:   # Geo-Polar's 0.05-deg grid onto the 0.03-deg one (nearest, then the land comes from the mask below)
                    gl = np.round(np.arange(la0, la1 + 1e-6, 0.03), 4); go = np.round(np.arange(lo0, lo1 + 1e-6, 0.03), 4)
                    jj = np.clip(np.searchsorted(lat, gl), 0, len(lat) - 1); ii = np.clip(np.searchsorted(lon, go), 0, len(lon) - 1)
                    F, lat, lon = F[np.ix_(jj, ii)], gl, go
                ok = np.isfinite(F).mean()
                if ok < 0.3: raise RuntimeError(f"only {ok:.0%} of the box has a value")
                print(f"temps: {name} from {s} for {day}, {F.shape[1]}x{F.shape[0]}, {ok:.0%} water, {np.nanmin(F):.1f}-{np.nanmax(F):.1f} F")
                return lat, lon, F, name, day
            except Exception as e:  # noqa: BLE001
                print(f"temps: {name} from {s} failed ({str(e)[:160]})")
    raise RuntimeError("no satellite temperature for Baja")


def rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; d = np.abs((b - a)[0] * (pts[:, 1] - a[1]) - (b - a)[1] * (pts[:, 0] - a[0])) / (np.hypot(*(b - a)) + 1e-12); i = int(np.argmax(d))
    if d[i] > eps: return np.vstack([rdp(pts[:i + 1], eps)[:-1], rdp(pts[i:], eps)])
    return np.array([a, b])


def simplify(s, eps):
    """rdp, also for closed rings (an eddy's isotherm, an island): split at the point farthest from the start first, or the
    two identical ends make every point look on the line and the ring collapses to nothing."""
    s = np.asarray(s, float)
    if len(s) > 3 and np.allclose(s[0], s[-1]):
        k = int(np.argmax(np.hypot(*(s - s[0]).T)))
        return np.vstack([rdp(s[:k + 1], eps)[:-1], rdp(s[k:], eps)])
    return rdp(s, eps)


def lines_of(lon, lat, field, levels, km=5.0, eps=0.006):
    fig, ax = plt.subplots(); cs = ax.contour(lon, lat, np.ma.masked_invalid(field), levels=levels); out = []
    for lev, segs in zip(cs.levels, cs.allsegs):
        keep = []
        for s in segs:
            s = np.asarray(s, float)
            if len(s) < 4: continue
            length = np.hypot(np.diff(s[:, 0]) * 111.32 * np.cos(np.radians(s[1:, 1])), np.diff(s[:, 1]) * 110.95).sum()
            if length < km: continue
            r = simplify(s, eps); keep.append([[round(float(x), 4), round(float(y), 4)] for x, y in r])
        out.append((float(lev), keep))
    plt.close(fig); return out


TIE_DEG = 1.5   # how far south of the main chart the easing reaches (about 90 nm)
TIE_MAX = 4.0   # F: a chart further from MUR than this along the edge, in the middle of its columns, is broken (they run 1 to 2 F apart), so Baja stays as it is


def tie_to_chart(lat, lon, F):
    """Ease MUR toward the main chart where the two meet, so the map has no false break along the chart's south edge (30.3 N).

    The main chart is satellites tuned to the buoys; MUR is a different blend and can run a degree or two apart from it (1.2 F
    cooler on average along the edge in Dec 2026). Along the strip where both reach, the difference is taken for each column
    (smoothed over about 15 miles of longitude) and added to MUR in full at the chart's edge, fading to nothing 1.5 degrees
    south. Columns the chart doesn't reach (the Sea of Cortez) are left as they are. Returns (F, tie) where tie has the
    per-column offsets for the app (to say so where it's eased), or (F, None) if the chart isn't this run's or is too old."""
    try:
        a = json.load(open(APP)); built = dt.datetime.strptime(a["built"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
        if (dt.datetime.now(dt.timezone.utc) - built).total_seconds() > 30 * H: print(f"temps: the main chart is from {a['built']}, too old to tie to"); return F, None
        g = a["grid"]; t = np.frombuffer(base64.b64decode(a["temp"].split(":", 1)[1]), np.uint8).astype(float).reshape(g["ny"], g["nx"])
        T = np.where(t == 255, np.nan, (5500 + 10 * t) / 100)
    except Exception as e:  # noqa: BLE001
        print(f"temps: no main chart to tie to ({str(e)[:120]})"); return F, None
    rows = [j for j in range(len(lat)) if g["lat0"] - 1e-6 <= lat[j] <= g["lat0"] + .2]   # the strip along the chart's south edge, where the two meet
    off = np.full(len(lon), np.nan)
    for i, lo in enumerate(lon):
        gi = int(round((lo - g["lon0"]) / g["res"]))
        if not 0 <= gi < g["nx"]: continue
        d = [T[int(round((lat[j] - g["lat0"]) / g["res"])), gi] - F[j, i] for j in rows]
        d = [x for x in d if np.isfinite(x)]
        if len(d) >= 2: off[i] = float(np.mean(d))
    ok = np.isfinite(off)
    if ok.sum() < 10: print("temps: too little overlap with the main chart to tie to"); return F, None
    k = np.ones(11); sm = np.convolve(np.where(ok, off, 0), k, "same") / np.maximum(np.convolve(ok.astype(float), k, "same"), 1e-9)
    sm = np.where(np.convolve(ok.astype(float), k, "same") > 0, sm, np.nan)
    if abs(np.nanmedian(sm)) > TIE_MAX: print(f"temps: the main chart runs {np.nanmin(sm):+.1f} to {np.nanmax(sm):+.1f} F against MUR along its edge, too far apart to be right: not tied"); return F, None
    taper = np.clip(1 - (g["lat0"] - lat) / TIE_DEG, 0, 1)
    F2 = F + np.where(np.isfinite(sm), sm, 0)[None, :] * taper[:, None]
    print(f"temps: tied to the main chart ({a['built']}): it runs {np.nanmean(off):+.2f} F against MUR along its edge (columns {np.nanmin(sm):+.2f} to {np.nanmax(sm):+.2f}), eased over {TIE_DEG} deg")
    return F2, {"chart": a["built"], "lat": g["lat0"], "deg": TIE_DEG, "off": [None if not np.isfinite(x) else round(float(x), 2) for x in sm]}


def temps_part():
    lat, lon, F, src, day = sst_nasa() if NASA_ON() else sst()
    F, tie = tie_to_chart(lat, lon, F)
    sea = np.isfinite(F)
    idx = distance_transform_edt(~sea, return_distances=False, return_indices=True)   # fill the land from the nearest water, so smoothing doesn't bleed
    Fs = gaussian_filter(F[idx[0], idx[1]], 1.0)
    dy = 0.03 * 60; dx = 0.03 * np.array([KX(x) for x in lat])[:, None]
    gy, gx = np.gradient(Fs, axis=(0, 1)); g = np.hypot(gx / dx, gy / dy)   # F per nautical mile
    g = np.where(sea, g, 0)
    gs = g[sea]; print(f"temps: gradient F/nm percentiles 50/90/95/98: {np.percentile(gs, 50):.3f} {np.percentile(gs, 90):.3f} {np.percentile(gs, 95):.3f} {np.percentile(gs, 98):.3f}")
    BRK = max(0.15, float(np.percentile(gs, 95)))   # F per nm: the steepest 5% of the water, never under 0.15 (MUR at 3 km is smoother than the main chart's blend, 0.22 there)
    brk = [l for _, ls in lines_of(lon, lat, g, [BRK]) for l in ls]
    lo, hi = math.floor(np.nanmin(F)), math.ceil(np.nanmax(F))
    iso = [{"f": f, "lines": ls} for f, ls in lines_of(lon, lat, np.where(sea, Fs, np.nan), list(range(lo, hi + 1)), km=8) if ls]
    v = np.clip(np.rint((F - 50) / 0.15), 0, 254); v[~sea] = 255
    land = json.load(open(LAND))
    t = {"src": src, "day": day, "lat0": round(float(lat[0]), 4), "lon0": round(float(lon[0]), 4), "res": 0.03, "nx": len(lon), "ny": len(lat),
         "temp": "t15:" + base64.b64encode(v.astype("u1").tobytes()).decode(), "range": [round(float(np.nanpercentile(F, 1)), 1), round(float(np.nanpercentile(F, 99)), 1)],
         "brk": brk, "iso": iso, "land": land["rings"], "brkCells": int((g >= BRK).sum()), **({"tie": tie} if tie else {})}
    print(f"temps: breaks {len(brk)} lines ({t['brkCells']} cells over {BRK} F/nm), degree lines {sum(len(x['lines']) for x in iso)}, land {len(land['rings'])} rings")
    return t


# ---------- currents: the Navy's global model ----------
def paired(u, v):
    """A current is one sample. A missing component disqualifies both, even before averaging."""
    if u.shape != v.shape: raise ValueError("current components use different grids")
    ok = np.isfinite(u) & np.isfinite(v)
    return np.where(ok, u, np.nan), np.where(ok, v, np.nan)


def hycom(n, s, w, e, t0, t1, stride=2):
    """(hours since 1970 [nt], lat[ny], lon[nx] (-180..180), U, V [nt, ny, nx] in cm/s, NaN on land)."""
    iso = lambda t: t.strftime("%Y-%m-%dT%H:00:00Z")
    u = f"{HYCOM}?var=water_u&var=water_v&north={n}&south={s}&west={w}&east={e}&horizStride={stride}&time_start={iso(t0)}&time_end={iso(t1)}&vertCoord=0&accept=netcdf"
    d = nc(get(u, 300))
    m = re.match(r"hours since (\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})", d["time"][1]["units"].decode() if isinstance(d["time"][1]["units"], bytes) else d["time"][1]["units"])
    base = dt.datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}:{m.group(3)}:00+00:00").timestamp() / H
    hrs = np.rint(base + d["time"][0].astype(float)).astype(int)
    lat = d["lat"][0].astype(float); lon = d["lon"][0].astype(float); lon = np.where(lon > 180, lon - 360, lon)
    def var(k):
        a, at = d[k]; x = a[:, 0].astype(float) if a.ndim == 4 else a.astype(float)
        if "_FillValue" in at: x[x == at["_FillValue"]] = np.nan
        x[np.abs(x) > 5] = np.nan
        return x * 100
    u, v = paired(var("water_u"), var("water_v"))
    if u.shape != (len(hrs), len(lat), len(lon)): raise ValueError("current grid does not match its axes")
    return hrs, lat, lon, u, v


def drift(hrs, U, V, t):
    """The 25-hour mean around hour t (the 3-hourly frames within 12 h, the two ends at half weight); None if under 6 frames."""
    w = np.where(np.abs(hrs - t) <= 12, np.where(np.abs(hrs - t) == 12, .5, 1.0), 0.0)
    if (w > 0).sum() < 6: return None
    k = w > 0; ww = w[k][:, None, None]
    u, v = U[k], V[k]
    ok = np.isfinite(u) & np.isfinite(v)
    weight = (ok * ww).sum(0)
    weight[weight < .6 * ww.sum()] = np.nan
    def mean(component):
        return (np.where(ok, component, 0) * ww).sum(0) / weight
    return mean(u), mean(v)


def unpack_i8(s):
    b = np.frombuffer(base64.b64decode(s.split(":", 1)[1]), np.int8).astype(float); b[b == -128] = np.nan; return b


def score_vs_radar(now):
    """Uphill/downhill agreement between the model's 25-hour drift and the 6 km radar's 25-hour average, over the same hours."""
    c = json.load(open(CUR)); g = next(x for x in c["grids"] if x.get("name") == "6 km" and not x.get("model"))
    a, b = (dt.datetime.fromisoformat(g[k].replace("Z", "+00:00")) for k in ("dayStart", "dayEnd"))
    hrs, lat, lon, U, V = hycom(33.7, 30.2, -120.4, -117.0, a - dt.timedelta(hours=3), b + dt.timedelta(hours=3), stride=1)
    k = (hrs >= a.timestamp() / H - .1) & (hrs <= b.timestamp() / H + .1)
    if k.sum() < 6: raise RuntimeError("the model doesn't cover the radar's hours")
    u, v = paired(U[k], V[k])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning); mu, mv = np.nanmean(u, 0), np.nanmean(v, 0)
    du, dv = unpack_i8(g["du"]).reshape(g["ny"], g["nx"]), unpack_i8(g["dv"]).reshape(g["ny"], g["nx"])
    agree = n = oa = on = 0   # (o: out past the islands, west of 118.3 W, where the model has no coast to get wrong)
    for j in range(g["ny"]):
        for i in range(g["nx"]):
            if not (np.isfinite(du[j, i]) and np.isfinite(dv[j, i])): continue
            la, lo = g["lat0"] + j * g["dlat"], g["lon0"] + i * g["dlon"]
            jj, ii = int(np.abs(lat - la).argmin()), int(np.abs(lon - lo).argmin())
            if abs(lat[jj] - la) > .05 or abs(lon[ii] - lo) > .05 or not np.isfinite(mu[jj, ii]): continue
            b = coastdir.bearing(la, lo)
            if b is None: continue
            r = math.radians(b); ra = du[j, i] * math.sin(r) + dv[j, i] * math.cos(r); ma = mu[jj, ii] * math.sin(r) + mv[jj, ii] * math.cos(r)
            if abs(ra) >= 3 and abs(ma) >= 3:
                n += 1; agree += (ra > 0) == (ma > 0)
                if lo < -118.3: on += 1; oa += (ra > 0) == (ma > 0)
    print(f"currents: the model's 25-hour drift vs the radar's ({g['dayStart']} to {g['dayEnd']}): uphill/downhill agree {agree}/{n}, out past the islands {oa}/{on}")
    return {"agree": round(agree / n, 3) if n else None, "n": n, "out": round(oa / on, 3) if on >= 20 else None, "nOut": on, "from": g["dayStart"], "to": g["dayEnd"]}


def score_days(old, qc):
    """One score per UTC day (the day's newest), the last 14 days, and their total: a single day swings a lot (57% one day, 45%
    the next in Dec 2026), so the app quotes the two weeks."""
    days = {h["to"][:10]: h for h in ((old or {}).get("qcDays") or []) if isinstance(h, dict) and h.get("to") and h.get("n")}
    if qc and qc.get("n"): days[qc["to"][:10]] = qc
    hist = [days[k] for k in sorted(days)][-14:]
    n = sum(h["n"] for h in hist); no = sum(h.get("nOut") or 0 for h in hist if h.get("out") is not None)
    tot = {"agree": round(sum(h["agree"] * h["n"] for h in hist) / n, 3) if n else None, "n": n, "days": len(hist),
           "out": round(sum(h["out"] * h["nOut"] for h in hist if h.get("out") is not None) / no, 3) if no else None, "nOut": no}
    return hist, tot


def currents_part(now, old=None):
    la0, la1, lo0, lo1 = BOX
    t0 = now.replace(minute=0, second=0, microsecond=0); t0 = t0 - dt.timedelta(hours=t0.hour % 3)
    hrs, lat, lon, U, V = hycom(la1 + 0.05, la0 - 0.05, lo0 - 0.1, lo1 + 0.1, t0 - dt.timedelta(hours=15), t0 + dt.timedelta(hours=87))
    if lat[0] > lat[-1]: lat, U, V = lat[::-1], U[:, ::-1], V[:, ::-1]
    ny2 = len(lat) // 2   # 0.08 x 0.16 deg as it comes; pairs of rows averaged to 0.16 x 0.16 (about 9 nm: plenty for open-ocean drift)
    U, V = paired(U, V)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        lat = lat[:2 * ny2].reshape(ny2, 2).mean(1); U = np.nanmean(U[:, :2 * ny2].reshape(len(hrs), ny2, 2, -1), 2); V = np.nanmean(V[:, :2 * ny2].reshape(len(hrs), ny2, 2, -1), 2)
    h0 = int(t0.timestamp() // H); frames = []
    for k in range(0, 13):
        d = drift(hrs, U, V, h0 + 6 * k)
        if d is None: break
        frames.append(d)
    if len(frames) < 5: raise RuntimeError(f"the model reaches only {len(frames)} frames ahead")
    q = lambda a: np.where(np.isfinite(a), np.clip(np.rint(a), -127, 127), -128).astype(np.int8)
    u, v = paired(np.stack([f[0] for f in frames]), np.stack([f[1] for f in frames]))
    spd = np.hypot(u[0], v[0]) / 51.444
    c = {"src": "U.S. Navy global ocean model (ESPC-D-V02, HYCOM 1/12°), hycom.org", "lat0": round(float(lat[0]), 4), "lon0": round(float(lon[0]), 4),
         "dlat": round(float(np.diff(lat).mean()), 5), "dlon": round(float(np.diff(lon).mean()), 5), "ny": len(lat), "nx": len(lon),
         "h0": h0, "step": 6, "n": len(frames), "u": "i8:" + base64.b64encode(q(u).tobytes()).decode(), "v": "i8:" + base64.b64encode(q(v).tobytes()).decode(),
         "modelTo": dt.datetime.fromtimestamp(int(hrs.max()) * H, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")}
    print(f"currents: {c['nx']}x{c['ny']} cells, {len(frames)} frames from {t0:%Y-%m-%d %H}Z, now median {np.nanmedian(spd):.2f} kn, max {np.nanmax(spd):.2f} kn")
    try: c["qc"] = score_vs_radar(now)
    except Exception as e:  # noqa: BLE001
        print(f"currents: no score against the radar this run ({str(e)[:160]})")
    c["qcDays"], c["qcAll"] = score_days(old, c.get("qc"))
    if c["qcAll"]["n"]: print(f"currents: over {c['qcAll']['days']} day(s) the drift had uphill/downhill right {c['qcAll']['agree']:.0%} of the time ({c['qcAll']['n']} radar cells)")
    return c


def live():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, name = repo.split("/", 1)
    try: return json.loads(get(f"https://{owner.lower()}.github.io/{name}/data/baja.json", 60, 1))
    except Exception:  # noqa: BLE001
        return None


def timed(fn, secs):
    """fn() in a thread, given up on after secs (a slow server must not hold the whole build: the step has a hard limit)."""
    box = {}
    def go():
        try: box["r"] = fn()
        except Exception as e: box["e"] = e  # noqa: BLE001
    th = threading.Thread(target=go, daemon=True); th.start(); th.join(secs)
    if th.is_alive(): raise TimeoutError(f"no answer within {secs:.0f} s")
    if "e" in box: raise box["e"]
    return box["r"]


def main():
    now = clock(); out = {"v": 1, "built": now.strftime("%Y-%m-%dT%H:%MZ"), "box": list(BOX)}
    old = live() or {}; force = os.environ.get("BAJA_FORCE") == "1"
    ot, oc = old.get("t"), old.get("c")
    # Comparison history outlives the forecast. Never reuse old vectors as new samples.
    history = oc if isinstance(oc, dict) else None
    if oc:
        errors = baja_frame_errors(oc)
        if not errors and (type(oc.get("h0")) not in (int, float) or not -6 <= now.timestamp() / H - oc["h0"] <= 30):
            errors.append("outside the chart's current age limit")
        if errors:
            print(f"::warning::Baja currents: ignoring unusable copy ({errors[0]})")
            oc = None
    # Both sources change once a day, so a young enough live copy is used as is (fewer requests to NASA's and the Navy's
    # servers, and a shorter build): MUR comes out a day behind, so yesterday's map is the newest there is; the model's
    # drift is anchored to the hour it was read and reaches 72 hours ahead, so a copy under 6 hours old loses nothing.
    # With SFC_BAJA_NASA=1 the map is made again from the file in hand every build (no request, and it meets this build's chart); the live
    # copy stays only when it is young and newer than the file, or there is no file; the stand-in's, only while no fresh file could replace it.
    c, fresh = nasa_copy() if NASA_ON() else (None, False); mine = c[4] if c else ""
    if not force and ot and (str(ot.get("src", "")).startswith("NASA JPL MUR") or (NASA_ON() and not fresh)) and ot.get("day", "") > mine and ot.get("day", "") >= (now - dt.timedelta(days=1)).strftime("%Y-%m-%d"):   # (a stand-in map is replaced as soon as MUR answers)
        out["t"] = ot; print(f"Baja temps: the live copy ({ot['day']}) is the newest MUR day")
    if not force and oc and now.timestamp() / H - oc.get("h0", 0) < 6:
        out["c"] = oc; print("Baja currents: the live copy is under 6 hours old")
    for key, part, budget, keep_h in (("t", temps_part, 150, 72), ("c", lambda: currents_part(now, history), 200, 30)):
        if key in out: continue
        try:
            result = timed(part, budget)
            if key == "c":
                errors = baja_frame_errors(result)
                if errors: raise ValueError(errors[0])
            out[key] = result
        except Exception as e:  # noqa: BLE001
            print(f"::warning::Baja {'temps' if key == 't' else 'currents'}: {str(e)[:200]}")
            x = oc if key == "c" else ot
            if x:
                age = (now.timestamp() - (dt.datetime.fromisoformat(x["day"] + "T12:00:00+00:00").timestamp() if key == "t" else x["h0"] * H)) / H
                if age <= keep_h: out[key] = x; print(f"Baja {key}: kept the live site's copy ({age:.0f} h old)")
    if "t" not in out and "c" not in out: print("::warning::No Baja data this run"); sys.stdout.flush(); os._exit(0)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print(f"baja.json: {os.path.getsize(OUT) // 1024} KB")
    sys.stdout.flush(); os._exit(0)   # (a request given up on may still hang in its thread; os._exit skips the log flush, hence the flush)


if __name__ == "__main__":
    main()
