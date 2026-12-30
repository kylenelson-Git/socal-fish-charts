"""Surface current forecast for the app (web/data/curfc.json), made from the HF radar's own record.

Why this way: NOAA's ocean model lost to "tomorrow looks like today" here (see model_currents.py), so the forecast is built the
way search-and-rescue short-term prediction is, from the radar itself. For every radar cell it adds up
  * the steady tide: five tidal rhythms (M2, S2, N2, K1, O1) fitted to the cell's last 30 days,
  * the background: the last 25 hours with that tide taken out, fading toward the 30-day average (96-hour time constant),
  * what the water is doing right now beyond those two, fading fast (6 hours),
  * and, in the outer waters only (past the near-shore radar), how the cell answers to the wind: fitted against the nearest
    offshore buoy's wind, then driven by the National Weather Service wind forecast (the app's own wind map), leaning 30% back
    to the wind blowing now because no wind forecast is perfect.
A two-month hindcast (pipeline/research/current_forecast_notes.md) picked these pieces: near shore the forecast calls uphill or
downhill right 93% of the time 12 hours out against 85% for today's reading held still; wind adds nothing there but 4 to 8 points
in the outer waters.

Honesty check every run: the same forecast is re-made for start times over the last 14 days, each only from data before its start,
and scored against what the radar then measured. The app shows those scores, so it never claims more than the last two weeks
earned. Wind forecasts are saved each run so the wind part is scored with the forecasts as they were really issued; if it stops
beating the windless forecast, it's switched off until it does again.

The phone gets the pieces, not maps: 26 small numbers per cell (35 where wind counts), so it can work out any hour to 72 hours
ahead, anywhere the radar reaches, with no network.

Keeps 48 days of hourly radar in pipeline/in (a few MB), adding only the new hours each run. If the radar can't be read, the
last good forecast on the live site stays (it knows its own start time, and the app stops using it once it's too old).
"""
import base64, datetime as dt, io, json, os, re, sys, time, urllib.error, urllib.request
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np
from scipy.io import netcdf_file

HERE = os.path.dirname(os.path.abspath(__file__))
IN, OUT, WINDJSON = os.path.join(HERE, "in"), os.path.join(HERE, "..", "web", "data", "curfc.json"), os.path.join(HERE, "..", "web", "data", "wind.json")
SKIP = [x for x in os.environ.get("SFC_SKIP", "").split(",") if x]   # pretend these hosts are down (testing), as in currents.py
SERVERS = [x for x in ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"] if x.split("/")[2] not in SKIP and not polite.ndbc_only()]
NDBC = "https://dods.ndbc.noaa.gov/thredds/dodsC"   # the same radar maps on NOAA's buoy center's server: often an hour or two fresher, and it answers when CoastWatch won't
NDS = {"ucsdHfrW2": "hfradar_uswc_2km", "ucsdHfrW6": "hfradar_uswc_6km"}
GRIDS = [("2 km", "ucsdHfrW2", (32.40, 33.62), (-118.70, -117.05)), ("6 km", "ucsdHfrW6", (30.30, 34.50), (-120.60, -115.80))]   # (the same boxes as currents.py)
NEAR = (32.40, 33.62, -118.70, -117.05)          # the near-shore radar's box: inside it the wind part is off
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
import coastdir  # noqa: E402   (v0.36: up the coast, cell by cell)
TIDES = [12.4206012, 12.0, 12.65834751, 23.93447213, 25.81933871]   # hours: M2, S2, N2, K1, O1
FIT_DAYS, SCORE_DAYS, KEEP_DAYS, HOURS, TAU_B, TAU_F = 30, 14, 48, 72, 96.0, 6.0
LEADS = [3, 6, 12, 24, 36, 48, 72]
STATIONS = ["46086", "46025", "46047", "46069"]   # offshore buoys with wind
LAM, WSCALE = 0.7, 0.95                            # trust in the wind forecast; forecast wind (10 m) to buoy height
ALPHA = "".join(chr(c) for c in range(35, 127) if c != 92)   # wind.json's packing (wind.py)
H = 3600
T_START, NET_END_S = time.monotonic(), 780   # daily.yml: timeout 900 python3 forecast_currents.py. The buoy center alone is waited on until NET_END_S: the sums take about 15 s, the live copy 60 s at most


def get(u, timeout=120, tries=2):
    err = None
    for a in range(tries):
        if polite.ndbc_only() and "noaa.gov" in u:
            left = NET_END_S - (time.monotonic() - T_START)
            if left < 1: raise err or RuntimeError("no time left this run")
            timeout = min(timeout, left)
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            if polite.ndbc_only() and isinstance(e, urllib.error.HTTPError) and e.code == 404: break   # not there: asking again won't help
            time.sleep(3 * (a + 1))
    raise err


# ---------- the radar's record: 48 days of hourly maps, kept between runs ----------
def newest_hour(ds):
    for s in SERVERS:
        try: return int(dt.datetime.fromisoformat(get(f"{s}/griddap/{ds}.csv?time%5B(last)%5D", 30).decode().strip().splitlines()[-1].replace("Z", "+00:00")).timestamp() // H)
        except Exception as e:  # noqa: BLE001
            print(f"  {s.split('/')[2]}: {e}")
    return None


def fetch(ds, la, lo, a, b, once=False):
    """Hours a..b: hours, lat, lon, u and v in cm/s, plus seconds and original m/s for the readings map only."""
    iso = lambda h: dt.datetime.fromtimestamp(h * H, dt.timezone.utc).strftime("%Y-%m-%dT%H:00:00Z")
    q = f"[({iso(a)}):1:({iso(b)})][({la[0]}):1:({la[1]})][({lo[0]}):1:({lo[1]})]"
    raw = None
    for s in SERVERS[:1] if once else SERVERS:
        try: raw = get(f"{s}/griddap/{ds}.nc?water_u{q},water_v{q}".replace("[", "%5B").replace("]", "%5D"), 180, 1 if once else 2); break
        except Exception as e:  # noqa: BLE001
            print(f"  {s.split('/')[2]}: {e}")
    if raw is None: raise RuntimeError("no server answered")
    with netcdf_file(io.BytesIO(raw), mmap=False) as f:
        seconds = np.array(f.variables["time"][:], dtype="float64")
        hrs = (seconds // H).astype("int64"); lat = np.array(f.variables["latitude"][:], dtype="float64"); lon = np.array(f.variables["longitude"][:], dtype="float64")
        def var(n):
            v = f.variables[n]; x = np.array(v[:], dtype="float32"); fill = getattr(v, "_FillValue", None)
            if fill is not None: x[x == fill] = np.nan
            x[np.abs(x) > 5] = np.nan   # m/s: past 10 knots is junk
            return x * 100, np.where(v[:] == fill, np.nan, v[:])
        u, east = var("water_u")
        v, north = var("water_v")
        return hrs, lat, lon, u, v, seconds, east, north


def dods(raw):
    """An OPeNDAP binary reply -> {name: array}: the arrays its header lists, in order (a grid's values, then its time, lat and lon)."""
    head, data = raw.split(b"\nData:\n", 1); out, pos = {}, 0
    for typ, name, dims in re.findall(r"(Byte|Int16|UInt16|Int32|UInt32|Float32|Float64)\s+(\w+)((?:\[\w+ = \d+\])+);", head.decode()):
        n = int(np.prod([int(x) for x in re.findall(r"= (\d+)", dims)])); pos += 8   # the count, sent twice
        code = {"Byte": "u1", "Int16": ">i4", "UInt16": ">u4", "Int32": ">i4", "UInt32": ">u4", "Float32": ">f4", "Float64": ">f8"}[typ]   # 16-bit numbers travel as 32
        size = np.dtype(code).itemsize * n; arr = np.frombuffer(data, code, n, pos); pos += size + ((4 - size % 4) % 4 if typ == "Byte" else 0)
        if name in out and not np.array_equal(out[name], arr): raise RuntimeError(f"the reply's copies of {name} differ (u's and v's own maps)")
        out.setdefault(name, arr)   # the time, lat and lon repeat with every grid, the same (checked): the first copy will do
    return out


def good_axis(x):
    """A grid axis worth comparing: nonempty, finite and 1-D (a NaN makes every difference test pass)."""
    x = np.asarray(x); return x.ndim == 1 and len(x) > 0 and np.issubdtype(x.dtype, np.number) and bool(np.isfinite(x).all())


def ndbc_axes(nds):
    """(lat, lon, hours, scale, fill, seconds): the hour bins to pick by, and the seconds listed, which a reply must repeat exactly."""
    a = dods(get(f"{NDBC}/{nds}.dods?lat,lon,time", 90)); das = get(f"{NDBC}/{nds}.das", 60).decode()
    blk = re.search(r"\n\s*u \{(.*?)\n\s*\}", das, re.S).group(1)
    return a["lat"].astype("float64"), a["lon"].astype("float64"), (a["time"].astype("int64") // H), float(re.search(r"scale_factor ([-\d.eE]+);", blk).group(1)), float(re.search(r"_FillValue (-?\d+);", blk).group(1)), a["time"].astype("float64")


def fetch_ndbc(nds, la, lo, a, b, axes, once=False):
    """The same as fetch(), from NDBC's copy (picked by index: nearest grid lines, the way ERDDAP picks its range)."""
    lat, lon, hrs, scale, fill, secs = axes; near = lambda x, v: int(np.abs(x - v).argmin())
    j0, j1 = sorted((near(lat, la[0]), near(lat, la[1]))); i0, i1 = sorted((near(lon, lo[0]), near(lon, lo[1])))
    t0, t1 = int(np.searchsorted(hrs, a)), int(np.searchsorted(hrs, b, "right")) - 1
    if t1 < t0: raise RuntimeError("no hours in that range")
    sel = f"%5B{t0}:1:{t1}%5D%5B{j0}:1:{j1}%5D%5B{i0}:1:{i1}%5D"; d = dods(get(f"{NDBC}/{nds}.dods?u{sel},v{sel}", 180, 1 if once else 2)); shape = (t1 - t0 + 1, j1 - j0 + 1, i1 - i0 + 1)
    # Dec 16, 2026 (plans/radar-axis-check.md): NDBC serves a rolling window by index. If it moved since the axes were read, the same
    # indexes are other hours: the reply's own time, lat and lon (u's and v's alike, dods()) must be the ones asked for, else refused.
    # Its times are the very seconds the axes listed (not only the same hour bins: half an hour off is another reading).
    same = lambda x, y: good_axis(x) and len(x) == len(y) and np.allclose(x, y, rtol=0, atol=1e-4)
    if not (np.array_equal(d["time"].astype("float64"), secs[t0:t1 + 1]) and same(d["lat"], lat[j0:j1 + 1]) and same(d["lon"], lon[i0:i1 + 1])):
        raise RuntimeError("its reply is for other hours or grid lines than the indexes asked for (its window moved?)")
    conv = lambda x: np.where(x == fill, np.nan, x.astype("float32") * scale * 100).reshape(shape)
    reading = lambda x: np.where(x == fill, np.nan, x.astype("float64") * scale).reshape(shape)
    return (hrs[t0:t1 + 1], lat[j0:j1 + 1], lon[i0:i1 + 1], conv(d["u"]), conv(d["v"]),
            d["time"], reading(d["u"]), reading(d["v"]))


def map_run(path):
    """Identify the local readings file and, on the builder, its run and attempt."""
    try:
        s = os.stat(path)
    except OSError:
        return ""
    return f"{os.getenv('GITHUB_RUN_ID', '')}:{os.getenv('GITHUB_RUN_ATTEMPT', '')}:{s.st_ino}:{s.st_mtime_ns}"


def map_samples(z, cells):
    """Original m/s by epoch hour, for currents.grid only."""
    hours, uv = z["map_hours"], z["map_uv"]
    if (hours.ndim != 1 or hours.dtype.kind not in "iu" or not 1 <= len(hours) <= 25
            or uv.shape != (len(hours), 2, cells) or uv.dtype.kind != "f"):
        raise ValueError("invalid map samples")
    hours = hours.tolist()
    if hours != sorted(set(hours)) or hours[-1] - hours[0] >= 25:
        raise ValueError("invalid map hours")
    return dict(zip(hours, uv))


def record(ds, la, lo, now_h):
    """The cell-by-hour record ending at the radar's newest hour: (h0, lat, lon, U[T, C], V[T, C]) in cm/s, NaN where missing."""
    path = os.path.join(IN, f"hfr_{ds}.npz"); old = None
    run = map_run(os.path.join(os.path.dirname(OUT), "currents.json"))
    recent = {}   # m/s for the map's 25-hour window only, separate from the forecast record
    try:
        with np.load(path) as z:
            old = (int(z["h0"]), z["lat"], z["lon"], z["u"], z["v"])
            if "map_hours" in z:
                try: recent = map_samples(z, old[3].shape[1])
                except Exception: pass  # optional metadata never determines whether the forecast can use the record
        # Dec 17, 2026 (plans/radar-axis-check.md): a kept grid every reply is checked against must itself be sound
        if not (good_axis(old[1]) and good_axis(old[2]) and old[3].ndim == 2 and len(old[3]) and old[3].shape[1] == len(old[1]) * len(old[2]) and old[4].shape == old[3].shape):
            print(f"  {ds}: the saved record's grid is unreadable (axes empty, not finite or not 1-D, or values not its cells); reading the whole {KEEP_DAYS} days again"); old = None
        elif old[1].min() > la[0] + .1 or old[1].max() < la[1] - .1 or old[2].min() > lo[0] + .1 or old[2].max() < lo[1] - .1:   # saved for a smaller box (v0.18 widened the chart)
            print(f"  {ds}: the saved record is for another box; reading the whole {KEEP_DAYS} days again"); old = None
    except Exception:  # noqa: BLE001
        pass
    if not old: recent.clear()
    srcs = []   # (newest hour, who, how to fetch hours a..b): the freshest first, the other as a spare
    e = newest_hour(ds) if SERVERS else None
    if e is not None and e <= now_h + 2: srcs.append((e, "CoastWatch", lambda a, b, once=False: fetch(ds, la, lo, a, b, once=True) if once else fetch(ds, la, lo, a, b)))
    if "dods.ndbc.noaa.gov" not in SKIP:
        try:
            ax = ndbc_axes(NDS[ds])
            if int(ax[2][-1]) <= now_h + 2: srcs.append((int(ax[2][-1]), "NDBC", lambda a, b, once=False: fetch_ndbc(NDS[ds], la, lo, a, b, ax, once)))
        except Exception as ex:  # noqa: BLE001
            print(f"  dods.ndbc.noaa.gov: {ex}")
    srcs.sort(key=lambda x: -x[0]); last = srcs[0][0] if srcs else None
    T = KEEP_DAYS * 24 + 1
    # Dec 16, 2026 (plans/radar-hour-regress.md): a source behind the kept record doesn't cut it back. The record ends at the newer
    # of the two; a kept end past now + 2 hours (the rule for a source's newest hour) is junk and isn't kept.
    kept_end = old[0] + len(old[3]) - 1 if old else None
    if kept_end is not None and kept_end > now_h + 2: kept_end = None
    end = max(x for x in (last, kept_end) if x is not None) if (last is not None or kept_end is not None) else None
    if end is None: raise RuntimeError(f"{ds}: no radar record and no server")
    h0 = end - T + 1; lat = lon = None; U = V = None
    def place(hrs, la_, lo_, u, v):
        nonlocal lat, lon, U, V
        # Dec 16-17, 2026 (plans/radar-axis-check.md): sound axes and u and v the hours and grid listed, checked before the first
        # placement sets the record's grid; then the record's own grid lines (not only as many), within 1e-3 degrees
        if not (good_axis(hrs) or len(hrs) == 0) or not (good_axis(la_) and good_axis(lo_)): raise RuntimeError("its lat or lon is empty, not finite or not 1-D")
        if u.shape != (len(hrs), len(la_), len(lo_)) or v.shape != u.shape: raise RuntimeError("its u and v are not the hours and grid it lists")
        if U is None: lat, lon = la_, lo_; U = np.full((T, len(la_) * len(lo_)), np.nan, "float32"); V = U.copy()
        same = lambda x, y: len(x) == len(y) and np.allclose(x, y, rtol=0, atol=1e-3)
        if not (same(la_, lat) and same(lo_, lon)): raise RuntimeError("it is on other grid lines than the record")
        n = len(la_) * len(lo_); i = hrs - h0; ok = (i >= 0) & (i < T); U[i[ok]] = u[ok].reshape(-1, n); V[i[ok]] = v[ok].reshape(-1, n)
    held = set()   # every hour a reply held this run
    off_hour = set()
    def take(src, a, b, once=False):
        """src's hours a..b placed (only those: a reply's hours outside them aren't used); the newest hour it held, or None."""
        nonlocal run
        hrs, la_, lo_, u, v, *raw = src[2](a, b, once=True) if once else src[2](a, b); m = (hrs >= a) & (hrs <= b)
        place(hrs[m], la_, lo_, u[m], v[m])
        if not m.any(): return None
        hi = int(hrs[m].max())
        if not raw:   # an hour-only reader supplies no map samples
            run = ""
            held.update(int(h) for h in hrs[m])
            return hi
        seconds, east, north = raw
        for k in np.flatnonzero(m):
            h = int(hrs[k])
            # A NumPy Float32 comparison can round the exact hour to the sample's precision.
            if float(seconds[k]) != h * H or h in held: off_hour.add(h)
            held.add(h)
            if h >= hi - 24:
                recent[h] = np.stack((east[k], north[k])).reshape(2, -1)
                if h in off_hour: recent[h].fill(np.nan)
        for h in list(recent):
            if not hi - 24 <= h <= hi: del recent[h]
        return hi
    have = h0 - 1
    if old:
        oh0, ola, olo, ou, ov = old; hrs = oh0 + np.arange(len(ou))
        place(hrs, ola, olo, np.where(ou == -128, np.nan, ou.astype("float32")).reshape(len(ou), len(ola), len(olo)), np.where(ov == -128, np.nan, ov.astype("float32")).reshape(len(ov), len(ola), len(olo)))
        have = min(end, oh0 + len(ou) - 1)
    a = max(h0, min(have, last if last is not None else have) - 5)   # the source's last few hours again: the radar fills in late, and QC empties some
    asked = have   # the last hour a source was asked for and answered
    top, last_src = None, None   # the newest hour any reply held, and who answered last
    while srcs and a <= end:
        b = min(a + 4 * 24 - 1, end); got = False
        for src in list(srcs):
            if b > src[0] and a > src[0]: continue   # this source doesn't reach these hours yet
            try:
                hi = take(src, a, min(b, src[0])); got = True; last_src = src; asked = max(asked, min(b, src[0]))
                if hi is not None: top = hi if top is None else max(top, hi)
                print(f"  {ds}: hours {a - h0} to {min(b, src[0]) - h0} of {T - 1} ({src[1]})", flush=True); break
            except Exception as ex:  # noqa: BLE001
                print(f"  {ds}: {src[1]} failed at hour {a - h0} ({ex})"); srcs.remove(src)   # down once is down for this run
        if not got: break
        a = b + 1
    # Dec 16, 2026 (plans/radar-axis-check.md): hours listed but left out at the end (a reply that stopped short of its newest hour)
    # are asked of the other source if it's up and lists them: once, one request, no retry. Only hours past both the kept record
    # and every hour a reply held: an hour a source sent, blank or thin, and a kept hour (an earlier withdrawal) stay as they are.
    lo_ = max(x for x in (top, have) if x is not None) + 1
    spare = next((s for s in srcs if s is not last_src and s[0] >= lo_), None) if last_src is not None and lo_ <= end else None
    if spare is not None:
        try: take(spare, lo_, min(end, spare[0]), once=True); asked = max(asked, min(end, spare[0])); print(f"  {ds}: hours {lo_ - h0} to {min(end, spare[0]) - h0} of {T - 1}, left out, from {spare[1]}", flush=True)
        except Exception as ex:  # noqa: BLE001
            print(f"  {ds}: {spare[1]} failed for the hours left out at {lo_ - h0} ({ex})")
    if U is None: raise RuntimeError(f"{ds}: nothing to work with")
    q = lambda x: np.where(np.isfinite(x), np.clip(np.rint(x), -127, 127), -128).astype("int8")
    # Dec 24, 2026: hours no source answered for (each failed partway, or doesn't reach them) aren't saved as the record's, or the next run, which rereads only the
    # record's last few hours, would never ask for them again
    n = min(T, asked - h0 + 1)
    # The hours a reply held this run and when it was saved: past_currents.freshen() trusts only those (plans/radar-late-reading.md)
    marks = {"got": sorted(held), "at": time.time(), "map_run": run} if held and not off_hour else {}
    if recent:
        hours = sorted(recent)
        marks.update(map_hours=hours, map_uv=[recent[h] for h in hours])
    if n > 0: os.makedirs(IN, exist_ok=True); np.savez_compressed(path, h0=h0, lat=lat, lon=lon, u=q(U[:n]), v=q(V[:n]), **marks)
    return h0, lat, lon, U, V


# ---------- the pieces ----------
def design(hours):
    cols = [np.ones_like(hours, dtype="float64")]
    for p in TIDES: w = 2 * np.pi / p; cols += [np.cos(w * hours), np.sin(w * hours)]
    return np.stack(cols, 1)


def fit(A, Y, need=0.4):
    """Least squares per cell with gaps: Y[t, c] (NaN where missing) on A[t, p] -> coef[c, p] (NaN where the cell has too few hours)."""
    M = np.isfinite(Y); Y0 = np.where(M, Y, 0).astype("float64"); P = A.shape[1]
    AA = (A[:, :, None] * A[:, None, :]).reshape(len(A), P * P)
    N = (M.T.astype("float64") @ AA).reshape(-1, P, P) + 1e-6 * np.eye(P)
    coef = np.linalg.solve(N, (Y0.T @ A)[:, :, None])[:, :, 0]
    coef[M.sum(0) < need * len(A)] = np.nan
    return coef


def nanmean(a, need=1):
    n = np.isfinite(a).sum(0); s = np.nansum(a, 0)
    with np.errstate(invalid="ignore", divide="ignore"): m = s / n
    m[n < need] = np.nan
    return m


def pieces(A, Y, t, R=None):
    """For one component Y[T, C] with design A[T, P] (tide, plus wind columns R[T, 4] when given), fitted on the 30 days up to
    hour index t: (coef[C, P(+4)], background[C], now-extra[C]). The forecast for hour index t+L is
    A[t+L] @ tide coefs (+ wind) + background * exp(-L/96) + extra * exp(-L/6), with the fitted average inside the first coef."""
    AW = A if R is None else np.concatenate([A[:len(R)], R], 1); w = slice(max(0, t - FIT_DAYS * 24 + 1), t + 1)
    k = fit(AW[w], Y[w]); res = Y[t - 24:t + 1] - AW[t - 24:t + 1] @ k.T
    bg = nanmean(res, 12); extra = np.nan_to_num(nanmean(res[-3:], 2) - bg)
    return k, bg, extra


def forecast(A, k, bg, extra, t, L, R=None):
    """The forecast for hour index t+L from pieces made at t. R[4] = the wind numbers to use (already leaned toward now)."""
    P = A.shape[1]; f = A[t + L] @ k[:, :P].T + bg * np.exp(-L / TAU_B) + extra * np.exp(-L / TAU_F)
    return f if R is None else f + k[:, P:] @ R


# ---------- wind: the offshore buoys' record, and the NWS forecast at them ----------
def runmean(x, w, need):
    ok = np.isfinite(x); c = np.concatenate([[0], np.cumsum(np.where(ok, x, 0))]); n = np.concatenate([[0], np.cumsum(ok)])
    i = np.arange(len(x)) + 1; j = np.maximum(i - w, 0); cnt = n[i] - n[j]
    with np.errstate(invalid="ignore", divide="ignore"): m = (c[i] - c[j]) / cnt
    m[cnt < need] = np.nan
    return m


BUOYS = {"46086": (32.491, -118.034), "46025": (33.749, -119.053), "46047": (32.433, -119.533), "46069": (33.67, -120.2),
         "46053": (34.241, -119.839), "46054": (34.265, -120.477)}   # (v0.18: the Santa Barbara Channel's two, for the wider chart)


def buoy_wind(h0, T):
    """{station: (lat, lon, PX[T], PY[T])}: hourly pseudo-stress (speed x wind vector, toward east/north, m2/s2), NaN where missing.
    From CoastWatch's copy of the buoy records in one request, or, if it won't answer, each buoy's own file at the buoy center
    (the last 45 days, enough for the 30-day fit)."""
    acc = {}
    def add(st, tm, wu, wv):
        i = int(tm // H) - h0
        if 0 <= i < T: sp = (wu * wu + wv * wv) ** .5; x = acc.setdefault(st, [np.zeros(T), np.zeros(T), np.zeros(T)]); x[0][i] += sp * wu; x[1][i] += sp * wv; x[2][i] += 1
    try:
        if not SERVERS: raise RuntimeError("not asked")
        a = dt.datetime.fromtimestamp(h0 * H, dt.timezone.utc)
        q = f"station,time,WSPU,WSPV&station=~%22({'|'.join(STATIONS)})%22&time%3E={a:%Y-%m-%dT%H}:00:00Z"
        for r in get(f"{SERVERS[0]}/tabledap/cwwcNDBCMet.csv?{q}", 240).decode().splitlines()[2:]:
            st, tm, wu, wv = r.split(",")
            if wu not in ("", "NaN") and wv not in ("", "NaN"): add(st, dt.datetime.fromisoformat(tm.replace("Z", "+00:00")).timestamp(), float(wu), float(wv))
    except Exception as e:  # noqa: BLE001
        print(f"  buoy winds from CoastWatch: {e}; asking the buoy center"); acc = {}
        for st in STATIONS:
            try:
                have = None
                if polite.ndbc_only(): import ndbc_all; have = ndbc_all.wind_rows(st)   # read for the buoys already (ndbc_all.py)
                if have is not None:
                    for tm, sp, di in have: add(st, tm, -sp * np.sin(np.deg2rad(di)), -sp * np.cos(np.deg2rad(di)))
                    continue
                for r in get(f"https://www.ndbc.noaa.gov/data/realtime2/{st}.txt", 90).decode().splitlines():
                    c = r.split()
                    if r.startswith("#") or len(c) < 7 or c[5] == "MM" or c[6] == "MM": continue
                    sp, di = float(c[6]), np.deg2rad(float(c[5]))   # speed, and the direction it blows FROM
                    add(st, dt.datetime(int(c[0]), int(c[1]), int(c[2]), int(c[3]), int(c[4]), tzinfo=dt.timezone.utc).timestamp(), -sp * np.sin(di), -sp * np.cos(di))
            except Exception as e2:  # noqa: BLE001
                print(f"  buoy {st}: {e2}")
    out = {}
    for st, (sx, sy, n) in acc.items():
        if st in BUOYS and (n > 0).sum() >= 24 * 20:   # a buoy with under 20 days of wind can't teach the cells much
            with np.errstate(invalid="ignore", divide="ignore"): out[st] = (*BUOYS[st], np.where(n > 0, sx / n, np.nan), np.where(n > 0, sy / n, np.nan))
    return out


def nws_wind(stations):
    """The NWS wind forecast (wind.json, made earlier this run) at each station: (first hour, {station: (PX[n], PY[n])}), hourly
    pseudo-stress at buoy height from the forecast's first frame to its last. None if there's no usable forecast."""
    try:
        w = json.load(open(WINDJSON)); t = np.array([dt.datetime.fromisoformat(x).timestamp() / H for x in w["t"]])
        if dt.datetime.now(dt.timezone.utc).timestamp() / H - t[0] > 30: return None   # an old wind file isn't a forecast
        out = {}; hrs = np.arange(int(np.ceil(t[0])), int(t[-1]) + 1)
        for st, (la, lo) in stations.items():
            i = int(round((lo - w["lon0"]) / w["res"])); j = int(round((la - w["lat0"]) / w["res"]))
            if not (0 <= i < w["nx"] and 0 <= j < w["ny"]): return None
            k = j * w["nx"] + i; u, v = [], []
            for s, d in zip(w["s"], w["d"]):
                a, b = ALPHA.find(s[k]), ALPHA.find(d[k])
                if a < 0 or b < 0: u.append(np.nan); v.append(np.nan); continue
                sp = a * 0.514444 * WSCALE; di = np.deg2rad(b * 4.0); u.append(-sp * np.sin(di)); v.append(-sp * np.cos(di))
            u, v = np.array(u), np.array(v); ok = np.isfinite(u)
            if ok.sum() < 8: return None
            hu, hv = np.interp(hrs, t[ok], u[ok]), np.interp(hrs, t[ok], v[ok]); sp = np.hypot(hu, hv); out[st] = (sp * hu, sp * hv)
        return int(hrs[0]), out
    except Exception as e:  # noqa: BLE001
        print(f"  no NWS wind forecast to use ({e})"); return None


def wind_archive(fc, now_h):
    """Forecasts as issued, kept 20 days (in/wind_fc_hist.json: {issue hour: [first hour, {station: [px, py]}]}), for the scoring."""
    path = os.path.join(IN, "wind_fc_hist.json")
    try: hist = json.load(open(path))
    except Exception:  # noqa: BLE001
        hist = {}
    if fc:
        f0, by = fc; n = HOURS + 30
        hist[str(now_h)] = [f0, {st: [[round(float(x), 2) for x in px[:n]], [round(float(x), 2) for x in py[:n]]] for st, (px, py) in by.items()}]
    hist = {k: v for k, v in hist.items() if now_h - int(k) <= 20 * 24}
    # one every 3 hours is plenty
    keep, lastk = {}, None
    for k in sorted(hist, key=int):
        if lastk is None or int(k) - lastk >= 3 or int(k) == now_h: keep[k] = hist[k]; lastk = int(k)
    os.makedirs(IN, exist_ok=True); json.dump(keep, open(path, "w"))
    return keep


class Wind:
    """Each outer cell answers to its nearest buoy. reg(g, t0, t) = the four wind numbers (last 6 h and last 24 h of pseudo-stress,
    east and north) at hour index t as known at t0: measured through t0, forecast after."""
    def __init__(self, obs, h0, T, clat, clon):
        self.names = [s for s in STATIONS if s in obs]; self.h0, self.T = h0, T
        la = np.array([obs[s][0] for s in self.names]); lo = np.array([obs[s][1] for s in self.names])
        self.grp = np.argmin(np.hypot((clat[:, None] - la[None]) * 60, (clon[:, None] - lo[None]) * 50), 1)
        self.px, self.py = [], []
        for g in range(len(self.names)):   # holes filled from the next nearest buoy, then by carrying the last value
            px, py = obs[self.names[g]][2].copy(), obs[self.names[g]][3].copy()
            for alt in np.argsort(np.hypot((la - la[g]) * 60, (lo - lo[g]) * 50))[1:]:
                hole = ~np.isfinite(px); px[hole], py[hole] = obs[self.names[alt]][2][hole], obs[self.names[alt]][3][hole]
            for x in (px, py):
                ok = np.isfinite(x)
                if ok.any(): idx = np.maximum.accumulate(np.where(ok, np.arange(len(x)), 0)); x[:] = np.where(ok | (idx > 0), x[idx], x[ok][0])
                else: x[:] = 0
            self.px.append(px); self.py.append(py)
        self.R = [np.stack([runmean(px, 6, 1), runmean(py, 6, 1), runmean(px, 24, 1), runmean(py, 24, 1)], 1) for px, py in zip(self.px, self.py)]   # measured, every hour

    def reg(self, g, t0, t, fc):
        """fc = (first hour, {station: (px, py)}) as issued near t0, or None (then the wind now is carried)."""
        if t <= t0 or not fc: return self.R[g][min(t, t0)]
        f0, by = fc; fx, fy = by[self.names[g]]
        def at(i):   # hour index i: measured through t0, forecast after (carried from its ends where it doesn't reach)
            if i <= t0: return self.px[g][i], self.py[g][i]
            j = min(max(i + self.h0 - f0, 0), len(fx) - 1); return fx[j], fy[j]
        xs = [at(i) for i in range(t - 23, t + 1)]
        m6 = np.mean(xs[-6:], 0); m24 = np.mean(xs, 0)
        return LAM * np.array([m6[0], m6[1], m24[0], m24[1]]) + (1 - LAM) * self.R[g][t0]


# ---------- the daily score: forecasts re-made over the last two weeks, against what the radar then measured ----------
def along(u, v, lat, lon): return coastdir.along(u, v, lat, lon)   # + up the coast at that point, - down, NaN past the line's ends
def along_b(u, v, b): return u * np.sin(b) + v * np.cos(b)       # b: each cell's up-coast bearing, radians


def score(A, U, V, mask, wind=None, archive=None, up=None):
    """{lead: {dir, hold, rms, n}} over cells in mask; with wind (and forecasts as issued in archive) for the wind variant.
    dir = of the cells where forecast and radar both run 3 cm/s or more along the coast, how often the forecast has the way right;
    hold = the same for the newest 3-hour reading held still. Both on the same checks (Dec 15, 2026): radar, forecast and held
    reading all 3 cm/s or more along the coast; nh (= n) says so."""
    T = len(U); cells = np.where(mask)[0]; acc = {L: np.zeros(7) for L in LEADS}; made = 0
    ub = up[cells] if up is not None else np.full(len(cells), np.nan)   # each cell's up-coast bearing (no bearing: the cell isn't scored)
    Uc, Vc = U[:, cells], V[:, cells]; fits = {}
    for t0 in range(T - 1 - SCORE_DAYS * 24, T - 1 - 3, 6):
        fc = None
        if wind is not None:
            keys = [int(k) for k in (archive or {}) if 0 <= (t0 + wind.h0) - int(k) <= 4]
            if not keys: continue
            f0, by = archive[str(max(keys))]; fc = (f0, {st: (np.array(x[0]), np.array(x[1])) for st, x in by.items()})
        day = t0 // 24
        if day not in fits:   # the fit: once a day, from the 30 days before it
            tf = day * 24 - 1; fits = {day: {}}
            if wind is None: fits[day][None] = (tf, np.arange(len(cells)), pieces(A, Uc, tf), pieces(A, Vc, tf))
            else:
                for g in np.unique(wind.grp[cells]):
                    idx = np.where(wind.grp[cells] == g)[0]; fits[day][g] = (tf, idx, pieces(A, Uc[:, idx], tf, wind.R[g]), pieces(A, Vc[:, idx], tf, wind.R[g]))
        made += 1; start = []   # per group: the day's tide (and wind) fit, with the background and "now" from the start hour itself
        for g, (tf, idx, (ku, _, _), (kv, _, _)) in fits[day].items():
            R = None if g is None else wind.R[g]; AW = A if R is None else np.concatenate([A[:len(R)], R], 1)
            ru, rv = Uc[t0 - 24:t0 + 1][:, idx] - AW[t0 - 24:t0 + 1] @ ku.T, Vc[t0 - 24:t0 + 1][:, idx] - AW[t0 - 24:t0 + 1] @ kv.T
            bu, bv = nanmean(ru, 12), nanmean(rv, 12); start.append((g, idx, ku, kv, bu, bv, np.nan_to_num(nanmean(ru[-3:], 2) - bu), np.nan_to_num(nanmean(rv[-3:], 2) - bv)))
        for L in LEADS:
            t = t0 + L
            if t + 1 >= T: continue
            fu, fv = np.full(len(cells), np.nan), np.full(len(cells), np.nan)
            for g, idx, ku, kv, bu, bv, eu, ev in start:
                Rf = None if g is None else wind.reg(g, t0, t, fc)
                fu[idx], fv[idx] = forecast(A, ku, bu, eu, t0, L, Rf), forecast(A, kv, bv, ev, t0, L, Rf)
            ou, ov = nanmean(Uc[t - 1:t + 2], 2), nanmean(Vc[t - 1:t + 2], 2); hu, hv = nanmean(Uc[t0 - 2:t0 + 1], 2), nanmean(Vc[t0 - 2:t0 + 1], 2)
            ok = np.isfinite(ou) & np.isfinite(fu) & np.isfinite(hu) & np.isfinite(ub)
            if not ok.any(): continue
            oa, fa, ha = along_b(ou, ov, ub)[ok], along_b(fu, fv, ub)[ok], along_b(hu, hv, ub)[ok]
            both = hb = (np.abs(oa) >= 3) & (np.abs(fa) >= 3) & (np.abs(ha) >= 3)   # the same checks for the forecast and "same as now"
            acc[L] += [ok.sum(), ((fu - ou)[ok] ** 2 + (fv - ov)[ok] ** 2).sum(), both.sum(), (np.sign(oa[both]) == np.sign(fa[both])).sum(), hb.sum(), (np.sign(oa[hb]) == np.sign(ha[hb])).sum(), ((hu - ou)[ok] ** 2 + (hv - ov)[ok] ** 2).sum()]
    out = {}
    for L in LEADS:
        n, se, both, agree, hb, hagree, hse = acc[L]
        if both >= 200: out[str(L)] = {"dir": round(100 * agree / both, 1), "hold": round(100 * hagree / max(hb, 1), 1), "rms": round(float((se / n) ** .5), 1), "holdRms": round(float((hse / n) ** .5), 1), "n": int(both), "nh": int(hb)}
    return out, made


def b64(a): return base64.b64encode(a.astype("int8").tobytes()).decode()


def start_hour(U):
    """The newest hour the radar really covered: over a quarter of the cells of the best hour in the day before it, as the readings (currents.py) ask. The app prints
    this hour and judges the forecast's age by it, so an hour with a cell or two (not all in yet, or emptied by quality control) can't be it (Dec 26, 2026)."""
    n = np.isfinite(U).sum(1); last = int(np.where(n > 0)[0].max()); near = n[max(0, last - 24):last + 1]
    return last - len(near) + 1 + int(np.where(near > .25 * near.max())[0].max())


def main():
    now_h = int(dt.datetime.now(dt.timezone.utc).timestamp() // H); grids, scores, t0s = [], {}, []
    wind_ok = True
    for name, ds, la, lo in GRIDS:
      try:   # one radar grid failing doesn't cost the other
        h0, lat, lon, U, V = record(ds, la, lo, now_h); T = len(U)
        t = start_hour(U)
        if now_h - (h0 + t) > 18: raise RuntimeError(f"{name}: the radar's newest hour is {now_h - (h0 + t)} hours old")
        U, V = U[:t + 1], V[:t + 1]; T = t + 1
        if T < (FIT_DAYS + 1) * 24: raise RuntimeError(f"{name}: only {T // 24} days of record so far")
        hours = (h0 + np.arange(T + HOURS + 1)).astype("float64"); A = design(hours)   # phases counted from 1970, so the phone can use the clock
        LA, LO = np.meshgrid(lat, lon, indexing="ij"); LA, LO = LA.ravel(), LO.ravel()
        seen = np.isfinite(U[-FIT_DAYS * 24:]).mean(0) >= 0.4
        outer = seen & ~((LA >= NEAR[0]) & (LA <= NEAR[1]) & (LO >= NEAR[2]) & (LO <= NEAR[3])) if name == "6 km" else np.zeros(len(LA), bool)
        ku, bu, eu = pieces(A, U, t); kv, bv, ev = pieces(A, V, t)
        UB = coastdir.bearings(LA, LO); sc, made = score(A, U, V, seen & ~outer if name == "6 km" else seen, up=UB); zone = "near" if name == "2 km" else "mid"
        scores[zone] = {**sc, "starts": made}; print(f"{name}: {int(seen.sum())} cells; {zone} " + ", ".join(f"{L}h {sc[str(L)]['dir']}% (held {sc[str(L)]['hold']}%)" for L in LEADS if str(L) in sc), flush=True)
        g = {"name": name, "lat0": float(lat[0]), "lon0": float(lon[0]), "dlat": float(lat[1] - lat[0]), "dlon": float(lon[1] - lon[0]), "ny": len(lat), "nx": len(lon)}
        P = A.shape[1]; pack = np.zeros((len(LA), 26), "float64")
        ok = seen & np.isfinite(ku[:, 0]) & np.isfinite(kv[:, 0]) & np.isfinite(bu) & np.isfinite(bv)
        # per cell: [mean, background, now-extra, 10 tide numbers] for east, then north. cm/s; tide numbers in half cm/s
        for o, (k, b, e) in ((0, (ku, bu, eu)), (13, (kv, bv, ev))):
            pack[:, o] = k[:, 0]; pack[:, o + 1] = b; pack[:, o + 2] = e; pack[:, o + 3:o + 13] = k[:, 1:P] * 2
        wg = None
        if name == "6 km":   # the outer waters' own windless score: radar only, so a failed buoy wind or NWS step can't cost it (Dec 15 review)
            plain = score(A, U, V, outer, up=UB)[0] if outer.sum() >= 30 else {}
            scores["outer"] = {**plain, "starts": made} if plain else None   # null = too few outer cells or checks to score; never the mid zone's score
        if name == "6 km" and outer.sum() >= 30:
            try:
                obs = buoy_wind(h0, T); wind = Wind(obs, h0, T, LA, LO) if len(obs) >= 2 else None
                if wind is None: raise RuntimeError("too few buoys reporting wind")
                fc = nws_wind({s: (obs[s][0], obs[s][1]) for s in wind.names}); arch = wind_archive(fc, now_h)
                withw, wmade = score(A, U, V, outer, wind, arch, up=UB)
                if wmade >= 20 and withw:   # enough forecasts-as-issued on file to judge the wind part here
                    better = np.mean([withw[L]["dir"] - plain[L]["dir"] for L in withw if L in plain and int(L) >= 12] or [0])
                    print(f"  outer waters with wind, scored on {wmade} starts: {better:+.1f} points on the way the water runs from 12 hours on")
                    if better < -1: wind_ok = False
                    else: scores["outer"] = {**withw, "starts": wmade, "wind": True}
                if fc is None: wind_ok = False
                print(f"  outer {int(outer.sum())} cells: " + ", ".join(f"{L}h {scores['outer'][str(L)]['dir']}%" for L in LEADS if str(L) in (scores["outer"] or {})) + ("" if wind_ok else " (wind part off this run)"))
                if wind_ok:
                    gains = np.zeros((len(LA), 8)); grp = np.zeros(len(LA), "int8"); W = []
                    for gi in range(len(wind.names)):
                        idx = np.where(outer & (wind.grp == gi))[0]
                        if len(idx):
                            (k1, b1, e1), (k2, b2, e2) = pieces(A, U[:, idx], t, wind.R[gi]), pieces(A, V[:, idx], t, wind.R[gi])
                            good = np.isfinite(k1[:, 0]) & np.isfinite(k2[:, 0]) & np.isfinite(b1) & np.isfinite(b2); idx = idx[good]
                            for o, (k, b, e) in ((0, (k1, b1, e1)), (13, (k2, b2, e2))):
                                pack[idx, o] = k[good, 0]; pack[idx, o + 1] = b[good]; pack[idx, o + 2] = e[good]; pack[idx, o + 3:o + 13] = k[good, 1:P] * 2
                            gains[idx, :4] = k1[good, P:]; gains[idx, 4:] = k2[good, P:]; grp[idx] = gi + 1; ok[idx] = True
                        W.append([[round(float(x), 2) for x in wind.reg(gi, t, t + L, fc)] for L in range(HOURS + 1)])
                    print(f"  wind answers: biggest {np.abs(gains).max():.2f} cm/s per m2/s2, typical {np.median(np.abs(gains[grp > 0])):.2f}")
                    wg = {"names": wind.names, "w": W, "gq": 0.01, "g": b64(np.clip(np.rint(gains / 0.01), -127, 127)), "grp": b64(grp)}
            except Exception as e:  # noqa: BLE001
                import traceback; print(f"  outer waters: no wind part this run ({e}; line {traceback.extract_tb(e.__traceback__)[-1].lineno}); the outer score stays the windless one"); wg = None
        pack[~ok] = 0; q = np.clip(np.rint(pack), -127, 127); q[~ok, 0] = -128   # -128 in the first slot = no forecast in this cell
        g["p"] = b64(q); g["cells"] = int(ok.sum())
        heard = (np.isfinite(U) & np.isfinite(V))[::-1]; silent = np.where(heard.any(0), heard.argmax(0), 127)   # hours since each place's last reading, at the start hour
        g["ago"] = b64(np.where(ok, np.minimum(silent, 127), 0))
        if wg: g["wind"] = wg
        grids.append(g); t0s.append(h0 + t)
      except Exception as ex:  # noqa: BLE001
        print(f"::warning::Current forecast: no {name} radar grid this run ({ex})")
    if not grids: raise RuntimeError("neither radar grid could be read")
    iso = lambda h: dt.datetime.fromtimestamp(h * H, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    out = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "t0": iso(min(t0s)), "t0h": int(min(t0s)), "hours": HOURS, "per": TIDES, "tauB": TAU_B, "tauF": TAU_F,
           "leads": LEADS, "box": list(NEAR), "score": scores, "scoreDays": SCORE_DAYS, "grids": grids,
           "src": "Made from the last 30 days of NOAA/Scripps HF radar (steady tide + background + what the water is doing now)" + ("; outer waters also use the NWS wind forecast" if any("wind" in g for g in grids) else "")}
    for g, h in zip(grids, t0s): g["t0h"] = int(h)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print(f"wrote curfc.json: {os.path.getsize(OUT) // 1024} KB, from {out['t0']}")


def keep_live():
    """No new forecast: the one on the live site carries on if it's still young enough to be useful."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return False
    owner, name = repo.split("/", 1)
    try:
        raw = get(f"https://{owner.lower()}.github.io/{name}/data/curfc.json", 60, 1); d = json.loads(raw)
        if time.time() / H - d["t0h"] > 40: return False
        open(OUT, "wb").write(raw); return True
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    try: main()
    except Exception as e:  # noqa: BLE001
        print(f"::warning::No new current forecast this run ({e}); " + ("the last good one stays." if keep_live() else "none to fall back on, so the app shows readings only."))
        sys.exit(0)
