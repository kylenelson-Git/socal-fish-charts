"""Wind, gusts, seas, rain chance and fog for the map's Wind mode (web/data/wind.json).

Source: the National Weather Service's gridded forecast (NDFD), the forecast behind every NWS point and marine forecast, read from
the NWS digital.weather.gov service on a regular grid every 1/8 degree (about 7 nautical miles) over the whole map, including
northern Baja's waters (forecast there by NOAA's Ocean Prediction Center). The service answers at most 100 points per request, so
the grid goes in 16 requests. Phones get this one file with the rest of the data: the layer works offline once loaded, and no
phone tells the NWS where it's looking.

Frames: every 3 hours for 3 days, then every 6 hours to day 5. Values between the NWS's own times are interpolated
(direction along the shorter way round).

Packing: one JSON-safe character per point per frame (characters 35-126 without the backslash = values 0-90; "!" = no value),
rows from the south, west to east, so gzip squeezes the smooth fields hard. Units: s, g = knots; d = direction the wind comes FROM
in 4-degree steps; w = significant wave height in half feet; r = chance of rain in the 12 hours around the frame, in 2% steps;
x = 1-3 for patchy fog, areas of fog, widespread or dense fog, plus 4 when thunderstorms are possible.

Baja (since v0.16): a second, coarser grid ("far": every 1/4 degree, 22-32 N, 118.75-109 W) down past Cabo, with its own
frame times. South of the border the same NDFD grids are made by the NWS's National Hurricane Center (its offshore forecasters
cover Mexico's Pacific waters and the Gulf of California); they carry wind, gusts and seas but no rain chance or fog.

Time budget (a run that NWS slowness killed from outside once left the app with no wind at all): the NWS requests get a fixed
number of seconds; whatever hasn't come back by then counts as missing. A grid short of data falls back to the last good copy,
kept in pipeline/in (it rides from run to run) and on the live site, as long as it still reaches a day ahead.

One hard deadline for the whole script (Dec 13, 2026: build 49145446097's wind.py was killed by the workflow's `timeout 420`
after the NWS had answered all 35 requests, because the wave model's server didn't answer and the wave step had no limit of its
own: two 75 s tries, a 75 s curl try, then the CSV form's 90 s try and 90 s curl try, about 440 s; the site went out with no
wind.json). Now: WIND_DEADLINE (default 360 s from the start) is the end of everything. The wave step and the live-site reads
get only the time left before it; at the deadline a watchdog writes the last good copy (marked "kept") and exits 0 with one
::warning:: line, whatever the script is waiting on; GRACE seconds are allowed for that, and KILL_AFTER is a last stop that
exits with no file at all (check.py then puts the last good copy back). Output is line-buffered (and daily.yml runs python3 -u),
so a run that is killed anyway still shows in the log where its time went.

Wave period and direction (p, q) come from NOAA's WaveWatch III wave model (the global 0.5-degree run, hourly to about 6 days
out), served by PacIOOS's ERDDAP, because the NDFD has wave height only. They're interpolated onto the same grid and kept only
where the NWS forecasts seas, so the height stays the NWS forecaster's and the model adds how long and from where:
p = peak wave period in half seconds; q = the direction the waves come FROM, in 4-degree steps. If the model doesn't answer,
the file goes out without them and the app shows height alone.
"""
import bisect, datetime as dt, json, math, os, sys, threading, time, urllib.parse, urllib.request
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, wait
from functools import lru_cache

OUT = "../web/data/wind.json"
API = "https://digital.weather.gov/xml/sample_products/browser_interface/ndfdXMLclient.php"
UA = polite.UA   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
LAT0, LON0, RES, NY, NX = 29.875, -120.75, 0.125, 39, 45   # the map's bounds (29.9-34.5 N, 120.6-115.4 W) plus a cell
FAR = (22.0, -118.75, 0.25, 41, 40)                          # Baja: 22-32 N (the whole Sea of Cortez), 118.75-109 W (lat0, lon0, res, ny, nx)
LAST = "in/wind_last.json"                                    # the last good file, kept between runs (the actions cache)
WAVES_LAST = "in/waves_last.json"                             # the last wave period/direction the model answered with (Dec 11, 2026)
WAVES_KEEP_H = 12                                             # ... used when it doesn't answer, if under this many hours old
BUDGET = float(os.environ.get("WIND_BUDGET", "190"))         # seconds for the NWS requests, main grid; Baja gets what's left of BUDGET_ALL
BUDGET_ALL = float(os.environ.get("WIND_BUDGET_ALL", "330"))
DEADLINE = float(os.environ.get("WIND_DEADLINE", "360"))     # seconds from the start: the end of everything (daily.yml stops the step at 420)
GRACE = 30                                                    # ... the most the fallback at the deadline may take (its live-site read)
KILL_AFTER = DEADLINE + GRACE + 10                            # ... and a last stop if even that hangs: exit 1, no file (check.py restores one)
WAVES_KEEP_S = 25                                             # the wave step ends this long before the deadline (kept waves, packing, writing)
T0 = time.time()                                              # the start (main() sets it again)
PHASE = "starting"                                            # what the script is doing, for the deadline's line
_write = threading.Lock()                                     # one writer of wind.json: the script's own end or the deadline's fallback
CHUNK = 100
ELEMENTS = "wspd=wspd&wdir=wdir&wgust=wgust&waveh=waveh&pop12=pop12&wx=wx"
HOURS = [3 * i for i in range(25)] + [72 + 6 * i for i in range(1, 9)]
ALPHA = "".join(chr(c) for c in range(35, 127) if c != 92)
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"
H = dt.timedelta(hours=1)


def fetch(pts):
    q = f"{API}?listLatLon={urllib.parse.quote(' '.join(f'{a:.3f},{b:.3f}' for a, b in pts))}&product=time-series&{ELEMENTS}"
    err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=120) as r:
                x = r.read()
            if b"<dwml" not in x[:2000]: raise ValueError(x[:200].decode("utf-8", "replace"))
            return x
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(5 * (attempt + 1))
    raise err


def series(times, el):
    """(sorted unix times, values) without the empty ones"""
    vals = [None if (v.text is None or v.get(NIL) == "true" or not v.text.strip()) else float(v.text) for v in el.findall("value")]
    pairs = sorted((t.timestamp(), v) for t, v in zip(times, vals) if v is not None)
    return [p[0] for p in pairs], [p[1] for p in pairs]


def fogcode(wc):
    code = 0
    for v in wc.findall("value"):
        kind, cov, inten = (v.get("weather-type") or ""), (v.get("coverage") or ""), (v.get("intensity") or "")
        if "fog" in kind: code = max(code & 3, 3 if cov == "widespread" or inten in ("heavy", "dense") else 2 if cov == "areas" else 1) | (code & 4)
        if "thunder" in kind: code |= 4
    return code


@lru_cache(maxsize=1)
def harbor_points():
    try:
        from harbor_weather import points
        return points(dict(lat0=LAT0, lon0=LON0, nx=NX, ny=NY, res=RES))
    except Exception:
        return set()  # the optional report must not cost a wind chunk


def parse(xml, pts):
    doc = ET.fromstring(xml)
    data = doc.find("data")
    harbor = os.environ.get("SFC_HARBOR_WEATHER") == "1"
    generated = doc.findtext("head/product/creation-date") if harbor else None
    if data is None: raise ValueError("no data in the NWS answer")
    lays = {}
    for tl in data.findall("time-layout"):
        st = [dt.datetime.fromisoformat(s.text) for s in tl.findall("start-valid-time")]
        en = [dt.datetime.fromisoformat(s.text) for s in tl.findall("end-valid-time")]
        lays[tl.findtext("layout-key")] = (st, en)
    keys = {}
    for loc in data.findall("location"):
        k, p = loc.findtext("location-key"), loc.find("point")
        keys[k] = (float(p.get("latitude")), float(p.get("longitude")))
    out = [None] * len(pts)
    for p in data.findall("parameters"):
        key = p.get("applicable-location", "")
        if not key.startswith("point"): continue
        i = int(key[5:]) - 1
        if not (0 <= i < len(pts)) or abs(keys[key][0] - pts[i][0]) > .02 or abs(keys[key][1] - pts[i][1]) > .02:
            raise ValueError(f"{key} came back at {keys.get(key)}, asked for {pts[i] if 0 <= i < len(pts) else '?'}")
        rec = {}
        lay = lambda el: lays.get(el.get("time-layout"), ([], []))
        for ws in p.findall("wind-speed"): rec["s" if ws.get("type") == "sustained" else "g"] = series(lay(ws)[0], ws)
        for d in p.findall("direction"):
            if d.get("type") == "wind": rec["d"] = series(lay(d)[0], d)
        for w in p.findall("water-state"):
            wv = w.find("waves")
            if wv is not None: rec["w"] = series(lay(w)[0], wv)
        for pp in p.findall("probability-of-precipitation"):
            st, en = lay(pp)
            vals = [None if (v.text is None or v.get(NIL) == "true") else float(v.text) for v in pp.findall("value")]
            rec["r"] = [(a.timestamp(), b.timestamp(), v) for a, b, v in zip(st, en, vals) if v is not None]
        for wx in p.findall("weather"):
            st = lay(wx)[0]
            rec["x"] = sorted((t.timestamp(), fogcode(wc)) for t, wc in zip(st, wx.findall("weather-conditions")))
        if generated and pts[i] in harbor_points():
            try:
                from harbor_weather import forecast_fields
                rec["harbor"] = forecast_fields(p, lays, generated)
            except (AttributeError, ValueError, TypeError, OverflowError, ImportError, OSError):
                pass  # an unavailable optional field must not cost the wind chunk
        out[i] = rec
    return out


def at(ser, t, angle=False):
    ts, vs = ser
    if not ts: return None
    k = bisect.bisect_left(ts, t)
    if k < len(ts) and ts[k] == t: return vs[k]
    a, b = (k - 1 if k > 0 else None), (k if k < len(ts) else None)
    if a is not None and b is not None and ts[b] - ts[a] <= 6.5 * 3600:
        f = (t - ts[a]) / (ts[b] - ts[a]); v1, v2 = vs[a], vs[b]
        if angle: return (v1 + f * (((v2 - v1 + 540) % 360) - 180)) % 360
        return v1 + f * (v2 - v1)
    near = min((j for j in (a, b) if j is not None), key=lambda j: abs(ts[j] - t))
    return vs[near] if abs(ts[near] - t) <= 1.6 * 3600 else None


# ---------- upwelling outlook ----------
# NW wind along this coast pushes the surface water offshore (Ekman transport runs 90 degrees to the right of the wind) and colder
# water comes up near the beach. Tested on two years of buoys (Dec 2024-Dec 2026, tools/upwelling_test.py): over 3 days with
# NW wind at the San Clemente Basin buoy (46086), the six nearshore buoys cooled about 1.5 F when the index below averaged over 1
# (a steady ~14 kn), and about 0.5 F at 0.6-1, against no change in lighter wind. The wind of the days BEFORE said nothing about
# the days after: the water answers within the same days. So this is a forecast: the NWS wind for the next 3 days at that buoy.
UP_AT, UP_NAME, COAST = (32.49, -118.03), "the San Clemente Basin buoy", 145.0   # the coast runs toward 145 deg (Dana Point to Point Loma)
RHOA, CD, RHOW, FCOR = 1.22, 1.3e-3, 1025.0, 2 * 7.292e-5 * math.sin(math.radians(32.8))
H10 = 1.19   # the NWS forecasts the wind at 10 m; the buoy measures it at about 4 m, where it's ~9% slower (stress ~19% less)
UP_STRONG, UP_MILD = 1.0 * H10, 0.6 * H10


def ekman(kn, frm):
    """offshore Ekman transport (m2/s per m of coast) for a wind of `kn` knots from `frm` degrees"""
    ms = kn * 0.5144; to = math.radians(frm + 180)
    along = ms * math.sin(to) * math.sin(math.radians(COAST)) + ms * math.cos(to) * math.cos(math.radians(COAST))
    return RHOA * CD * ms * along / (RHOW * FCOR)


def upwelling(recs, t0):
    """the next 72 hours at UP_AT (bilinear between the 4 grid points around it): the 3-day mean index, each day's, the wind"""
    y, x = (UP_AT[0] - LAT0) / RES, (UP_AT[1] - LON0) / RES; j0, i0 = int(y), int(x); fy, fx = y - j0, x - i0
    corners = [(j0, i0, (1 - fy) * (1 - fx)), (j0, i0 + 1, (1 - fy) * fx), (j0 + 1, i0, fy * (1 - fx)), (j0 + 1, i0 + 1, fy * fx)]
    rows = []
    for h in range(0, 73, 3):
        t = t0 + h * H; ts = t.timestamp(); acc = kn = ux = uy = wsum = 0.0
        for j, i, w in corners:
            r = recs[j * NX + i] or {}
            s = at(r["s"], ts) if r.get("s") else None; d = at(r["d"], ts, angle=True) if r.get("d") else None
            if s is None or d is None: continue
            acc += w * ekman(s, d); kn += w * s; ux += w * s * math.sin(math.radians(d)); uy += w * s * math.cos(math.radians(d)); wsum += w
        if wsum >= .5: rows.append((t, acc / wsum, kn / wsum, ux / wsum, uy / wsum))
    if len(rows) < 20: return None   # not enough of the 3 days forecast
    la = dt.timezone(dt.timedelta(hours=-8))   # the days are named in Pacific standard time (DST: an hour off at the edges, fine)
    days = {}
    for t, u, *_ in rows: days.setdefault(t.astimezone(la).date().isoformat(), []).append(u)
    ui = sum(r[1] for r in rows) / len(rows)
    frm = math.degrees(math.atan2(sum(r[3] for r in rows), sum(r[4] for r in rows))) % 360
    level = "strong" if ui >= UP_STRONG else "mild" if ui >= UP_MILD else None
    return {"at": UP_NAME, "ui": round(ui, 2), "kn": round(sum(r[2] for r in rows) / len(rows)), "from": round(frm),
            "days": [[d, round(sum(v) / len(v), 2)] for d, v in days.items() if len(v) >= 3], "level": level,
            "t0": rows[0][0].isoformat(timespec="minutes"), "t1": rows[-1][0].isoformat(timespec="minutes"),
            "strong": round(UP_STRONG, 2), "mild": round(UP_MILD, 2)}


def rain_at(wins, t):
    for a, b, v in wins:
        if a <= t < b: return v
    return None


def x_at(seq, t):
    """Fog/thunder code for time t: the NWS weather block that holds t. NDFD's weather comes in 3-hour blocks for 3 days, then 6-hour
    blocks, and only the starts are listed, so a block runs to the next start: at most 6 hours (Dec 15 review: a fixed 3-hour reach read
    frames 4 to 5 hours into a 6-hour block, which this file's 6-hourly frames hit on some runs' hours, as no fog). The last block
    runs as long as the one before it."""
    best = None
    for k, (tt, c) in enumerate(seq):
        if tt > t + 1800: break
        step = seq[k + 1][0] - tt if k + 1 < len(seq) else (tt - seq[k - 1][0] if k else 3 * 3600)
        if t - tt <= min(6 * 3600, max(3 * 3600, step)): best = c
    return best


WW3 = "https://pae-paha.pacioos.hawaii.edu/erddap/griddap/ww3_global.csv"
WLAT0, WLON0, WRES = 21.5, 239.5, 0.5   # the model's nodes that cover the map and Baja, longitude 0-360 east
WNY, WNX = 27, 25


def ww3(frames):
    """WaveWatch III at its nodes over the map and Baja: {time: {(j, i): (period, direction)}}, or None.

    Asked as NetCDF (about 270 KB, against 1.6 MB of CSV: the server makes it in a couple of seconds instead of ten, which is
    what timed out from GitHub's machines in Dec 2026), only to the last frame needed; CSV is the fallback."""
    import io
    t0, t1 = frames[0].strftime("%Y-%m-%dT%H:00:00Z"), frames[-1].strftime("%Y-%m-%dT%H:00:00Z")
    sel = f"[({t0}):3:({t1})][(0.0)][({WLAT0}):1:({WLAT0 + WRES * (WNY - 1)})][({WLON0}):1:({WLON0 + WRES * (WNX - 1)})]"
    q = "?" + urllib.parse.quote(f"Tper{sel},Tdir{sel}", safe="[]():,=")
    UA = {"User-Agent": polite.UA}   # Dec 15, 2026: PacIOOS is not a noaa.gov host, so install() left the old agent here (urllib and curl)

    end = T0 + DEADLINE - WAVES_KEEP_S   # every try, the curl one included, ends by then (Dec 13: up to ~440 s without it)
    room = lambda want: min(want, end - time.time())

    def fetch(url, tries=2, timeout=75):
        kind = url.split('?')[0].rsplit('.', 1)[1]
        for attempt in range(tries):
            if room(timeout) < 5: print(f"waves: no time left for WaveWatch III ({kind}) before the deadline"); return None
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=room(timeout)) as r: return r.read()
            except Exception as e:  # noqa: BLE001
                print(f"waves: WaveWatch III ({kind}) try {attempt + 1}: {e}"); time.sleep(max(0, min(4, room(4))))
        import subprocess   # some networks reset Python's connection to this server but not curl's
        t = room(timeout)
        if t < 5: print(f"waves: no time left for the curl try ({kind}) before the deadline"); return None
        try:
            p = subprocess.run(["curl", "-g", "-sS", "--max-time", str(int(t)), "-A", UA["User-Agent"], url], capture_output=True, timeout=t + 3)   # -g: the brackets are the request, not a pattern
            if p.returncode == 0 and len(p.stdout) > 200: print("waves: WaveWatch III through curl"); return p.stdout
        except Exception as e:  # noqa: BLE001
            print(f"waves: curl: {e}")
        return None

    grid = {}   # time -> {(j, i): (period, direction)}
    raw = fetch(WW3.replace(".csv", ".nc") + q)
    if raw:
        try:
            from scipy.io import netcdf_file
            with netcdf_file(io.BytesIO(raw), mmap=False) as f:
                tt = f.variables["time"][:].astype(float); la = f.variables["latitude"][:].astype(float); lo = f.variables["longitude"][:].astype(float)
                P = f.variables["Tper"][:].astype(float); D = f.variables["Tdir"][:].astype(float)
                fill = lambda v: getattr(f.variables[v], "_FillValue", None)
                fp, fd = fill("Tper"), fill("Tdir")
            if P.ndim == 4: P, D = P[:, 0], D[:, 0]
            for n, t in enumerate(tt):
                key = dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:00:00Z"); g = grid.setdefault(key, {})
                for a, y in enumerate(la):
                    for b, x in enumerate(lo):
                        pv, dv = P[n, a, b], D[n, a, b]
                        if not (math.isfinite(pv) and math.isfinite(dv)) or (fp is not None and pv == fp) or (fd is not None and dv == fd) or pv <= 0: continue
                        g[(round((y - WLAT0) / WRES), round((x - WLON0) / WRES))] = (float(pv), float(dv))
            grid = {k: v for k, v in grid.items() if v}
        except Exception as e:  # noqa: BLE001
            print(f"waves: couldn't read the NetCDF ({str(e)[:120]})"); grid = {}
    if not grid:
        raw = fetch(WW3 + q, tries=1, timeout=90)
        for line in (raw.decode(errors="replace") if raw else "").splitlines()[2:]:
            c = line.split(",")
            if len(c) < 6 or c[4] in ("NaN", "") or c[5] in ("NaN", ""): continue
            j, i = round((float(c[2]) - WLAT0) / WRES), round((float(c[3]) - WLON0) / WRES)
            grid.setdefault(c[0], {})[(j, i)] = (float(c[4]), float(c[5]))
    if not grid: return None
    for g in grid.values():   # one ring of reach past the model's coastline, so near-shore points have a value to lean on
        add = {}
        for j in range(WNY):
            for i in range(WNX):
                if (j, i) in g: continue
                nb = [g[(j + dj, i + di)] for dj in (-1, 0, 1) for di in (-1, 0, 1) if (j + dj, i + di) in g]
                if nb: add[(j, i)] = (sum(v[0] for v in nb) / len(nb), circ([v[1] for v in nb]))
        g.update(add)
    return grid


def waves(grid, frames, pts, seas):
    """Peak wave period (s) and direction (degrees FROM) at each point and frame. seas[f][k] is the NDFD seas character."""
    per, dirs = [], []
    for f, fr in enumerate(frames):
        g = grid.get(fr.strftime("%Y-%m-%dT%H:00:00Z")) if grid else None
        rp, rd = [], []
        for k, (lat, lon) in enumerate(pts):
            if not g or seas[f][k] == "!": rp.append(None); rd.append(None); continue
            y, x = (lat - WLAT0) / WRES, (lon + 360 - WLON0) / WRES
            j0, i0 = min(WNY - 2, max(0, int(y))), min(WNX - 2, max(0, int(x))); ty, tx = y - j0, x - i0
            acc = [(g[(j0 + dj, i0 + di)], (ty if dj else 1 - ty) * (tx if di else 1 - tx)) for dj in (0, 1) for di in (0, 1) if (j0 + dj, i0 + di) in g]
            w = sum(a[1] for a in acc)
            if w < .05: rp.append(None); rd.append(None); continue
            rp.append(sum(a[0][0] * a[1] for a in acc) / w); rd.append(circ([a[0][1] for a in acc], [a[1] for a in acc]))
        per.append(rp); dirs.append(rd)
    return per, dirs


def circ(angles, weights=None):   # the average of directions, the short way round
    import math
    weights = weights or [1] * len(angles)
    x = sum(w * math.cos(math.radians(a)) for a, w in zip(angles, weights)); y = sum(w * math.sin(math.radians(a)) for a, w in zip(angles, weights))
    return math.degrees(math.atan2(y, x)) % 360


def map_waves(old, times, n, tol_h=3):
    """A saved copy's period/direction rows ({t, p, q}) for this run's forecast times: each takes the saved time nearest it within
    tol_h hours ('!' where none). None if under 8 times line up or the rows are another grid's width."""
    try:
        ot = [dt.datetime.fromisoformat(t) for t in old["t"]]; P, Q = old["p"], old["q"]
    except Exception:  # noqa: BLE001
        return None
    if not ot or len(P) < len(ot) or len(Q) < len(ot) or any(len(r) != n for r in P[:len(ot)] + Q[:len(ot)]): return None
    rp, rq, hit = [], [], 0
    for t in times:
        t = dt.datetime.fromisoformat(t); k = min(range(len(ot)), key=lambda i: abs(ot[i] - t))
        if abs(ot[k] - t) <= dt.timedelta(hours=tol_h): rp.append(P[k]); rq.append(Q[k]); hit += 1
        else: rp.append("!" * n); rq.append("!" * n)
    return (rp, rq) if hit >= 8 else None


def kept_waves(times, n, now, far_times=None, far_n=None):
    """When WaveWatch III doesn't answer: the newest saved period/direction under WAVES_KEEP_H hours old, from WAVES_LAST
    (written whenever the model answers) or the live site's wind.json (its wave time, else its build time).
    {src, wbuilt, p, q, far: (p, q) or None}, or None."""
    cands = []
    try:
        if os.path.exists(WAVES_LAST): cands.append(("kept copy", json.load(open(WAVES_LAST))))
    except Exception:  # noqa: BLE001
        pass
    try:
        raw = live_copy()
        if raw:
            d = json.loads(raw)
            if d.get("p") and d.get("q"): cands.append(("live site", {**d, "wbuilt": d.get("wbuilt") or d.get("built")}))
    except Exception:  # noqa: BLE001
        pass
    best = None
    for src, c in cands:
        try: age = now - dt.datetime.fromisoformat(c["wbuilt"])
        except Exception:  # noqa: BLE001
            continue
        if age > dt.timedelta(hours=WAVES_KEEP_H): continue
        m = map_waves(c, times, n)
        if m and (best is None or c["wbuilt"] > best["wbuilt"]):
            fo = c.get("far") or {}
            fm = map_waves(fo, far_times, far_n) if far_times and fo.get("p") else None
            best = {"src": src, "wbuilt": c["wbuilt"], "p": m[0], "q": m[1], "far": fm}
    return best


def ch(v, scale=1.0):
    return "!" if v is None else ALPHA[max(0, min(90, round(v * scale)))]


LIVE_BY = None   # the time a live-site read must end by: before the deadline (set in main), or the deadline's GRACE (set at the deadline)


def live_copy():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, name = repo.split("/", 1)
    t = 60 if LIVE_BY is None else min(60, LIVE_BY - time.time())
    if t < 2: print("wind: no time left to read the live site's copy"); return None
    try:
        with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{name}/data/wind.json", timeout=t) as r: return r.read()
    except Exception:  # noqa: BLE001
        return None


def save(path, d):
    """write whole or not at all (a stop half-way leaves the old file, never half a file)"""
    tmp = path + ".part"; json.dump(d, open(tmp, "w"), separators=(",", ":")); os.replace(tmp, path)


def keep_last_good(now, why):
    """The last good copy in place of this run's, marked kept: (src, built), or None when there is none. Prints one line."""
    old = last_good(now)
    if not old: return None
    src, d = old
    if "far" in d and dt.datetime.fromisoformat(d["far"]["t"][-1]) < now + dt.timedelta(hours=24): d.pop("far")
    d["kept"] = src
    os.makedirs(os.path.dirname(OUT), exist_ok=True); save(OUT, d)
    print(f"::warning::wind: {why}; kept the last good copy ({src}, built {d['built']})")
    return src, d["built"]


def watchdog():
    """At the deadline: the last good copy, one clear line, exit 0, whatever the script is waiting on. Never after the script's own write."""
    global LIVE_BY
    time.sleep(max(0, T0 + DEADLINE - time.time()))
    with _write:
        LIVE_BY = T0 + DEADLINE + GRACE - 3
        try: kept = keep_last_good(dt.datetime.now(dt.timezone.utc), f"stopped at its {DEADLINE:.0f}-second deadline ({PHASE})")
        except Exception as e:  # noqa: BLE001
            kept = None; print(f"wind: the last good copy couldn't be written ({e})")
        if not kept: print(f"::warning::wind: stopped at its {DEADLINE:.0f}-second deadline ({PHASE}) with no good copy to fall back on; no wind.json from this run")
        sys.stdout.flush(); os._exit(0 if kept else 1)


def last_stop():
    print(f"::warning::wind: still not done {KILL_AFTER:.0f} s after the start; stopped with no wind.json (check.py puts the last good copy back)")
    sys.stdout.flush(); os._exit(1)


def grid_pts(lat0, lon0, res, ny, nx): return [(lat0 + res * j, lon0 + res * i) for j in range(ny) for i in range(nx)]


def fetch_all(pts, ex, deadline):
    """NDFD records for the points, asked in chunks of 100 at once (4 at a time). Chunks not back by the deadline count as missing."""
    chunks = [pts[k:k + CHUNK] for k in range(0, len(pts), CHUNK)]
    futs = {ex.submit(lambda c: parse(fetch(c), c), c): n for n, c in enumerate(chunks)}
    done, late = wait(futs, timeout=max(1.0, deadline - time.time()))
    recs = [None] * len(pts)
    for fu in done:
        n = futs[fu]
        try: part = fu.result()
        except Exception as e:  # noqa: BLE001
            print(f"wind: chunk {n + 1} of {len(chunks)} failed ({str(e)[:120]})"); continue
        recs[n * CHUNK:n * CHUNK + len(part)] = part
    for fu in late: fu.cancel()
    if late: print(f"wind: {len(late)} of {len(chunks)} requests still out at the deadline")
    return recs


def pack(recs, frames, keys):
    out = {k: [] for k in keys}
    for f in frames:
        t = f.timestamp(); row = {k: [] for k in keys}
        for r in recs:
            r = r or {}
            if "s" in row: row["s"].append(ch(at(r["s"], t) if "s" in r else None))
            if "g" in row: row["g"].append(ch(at(r["g"], t) if "g" in r else None))
            if "d" in row: d = at(r["d"], t, angle=True) if "d" in r else None; row["d"].append("!" if d is None else ALPHA[round(d / 4) % 90])
            if "w" in row: row["w"].append(ch(at(r["w"], t) if "w" in r else None, 2))
            if "r" in row: row["r"].append(ch(rain_at(r["r"], t) if "r" in r else None, .5))
            if "x" in row: row["x"].append(ch(x_at(r["x"], t) if "x" in r else None))
        for k in out: out[k].append("".join(row[k]))
    return out


def last_good(now):
    """The newest earlier wind.json that still reaches a day ahead: the one kept in pipeline/in, else the live site's."""
    best = None
    for src, raw in (("cache copy", open(LAST, "rb").read() if os.path.exists(LAST) else None), ("live site", None)):
        if src == "live site": raw = live_copy()
        if not raw: continue
        try:
            d = json.loads(raw)
            if dt.datetime.fromisoformat(d["t"][-1]) > now + dt.timedelta(hours=24) and (best is None or d["built"] > best[1]["built"]): best = (src, d)
        except Exception:  # noqa: BLE001
            continue
    return best


def main():
    global T0, PHASE, LIVE_BY
    try: sys.stdout.reconfigure(line_buffering=True)   # each line reaches the log as it's printed (a killed run once showed nothing)
    except Exception: pass  # noqa: BLE001
    T0 = t_start = time.time(); now = dt.datetime.now(dt.timezone.utc); LIVE_BY = T0 + DEADLINE - 5
    threading.Thread(target=watchdog, daemon=True).start()
    stop = threading.Timer(KILL_AFTER, last_stop); stop.daemon = True; stop.start()
    t0 = now.replace(minute=0, second=0, microsecond=0)
    frames = [t0 + h * H for h in HOURS]
    pts = grid_pts(LAT0, LON0, RES, NY, NX); fpts = grid_pts(*FAR)
    ex = ThreadPoolExecutor(4)
    PHASE = "waiting on the NWS, main grid"
    print(f"wind: asking the NWS for {len(pts)} points in {-(-len(pts) // CHUNK)} requests ({BUDGET:.0f} s for them; deadline {DEADLINE:.0f} s)")
    recs = fetch_all(pts, ex, t_start + BUDGET)
    have = sum(1 for r in recs if r and r.get("s") and r["s"][0])
    print(f"wind: main grid at {have} of {len(pts)} points ({time.time() - t_start:.0f} s)")
    if have < .7 * len(pts):
        print(f"wind: NWS forecast at only {have} of {len(pts)} points")
        with _write:
            PHASE = "falling back"
            kept = keep_last_good(now, f"NWS forecast at only {have} of {len(pts)} points")
            if kept: sys.stdout.flush(); os._exit(0)   # (requests still hanging in their threads must not hold the step open)
            print("::warning::wind: no NWS forecast and no good copy to fall back on"); sys.stdout.flush(); os._exit(1)
    try:
        up = upwelling(recs, t0); print(f"upwelling outlook: {up}")
    except Exception as e:  # noqa: BLE001
        up = None; print(f"::warning::Upwelling outlook failed ({e})")
    out = pack(recs, frames, "sgdwrx")
    # Baja: the same forecast from the NHC's offshore grids, with whatever time is left
    far = None
    left = t_start + BUDGET_ALL - 70 - time.time()   # (70 s kept for the wave model and writing)
    if left > 40:
        PHASE = "waiting on the NWS, Baja grid"
        frecs = fetch_all(fpts, ex, time.time() + left); fhave = sum(1 for r in frecs if r and r.get("s") and r["s"][0])
        if fhave >= .5 * len(fpts):
            far = {"lat0": FAR[0], "lon0": FAR[1], "res": FAR[2], "ny": FAR[3], "nx": FAR[4], "t": [f.isoformat(timespec="seconds") for f in frames], **pack(frecs, frames, "sgdw")}
            print(f"wind, Baja: {fhave} of {len(fpts)} points ({time.time() - t_start:.0f} s)")
        else: print(f"wind, Baja: forecast at only {fhave} of {len(fpts)} points")
    else: print("wind, Baja: no time left this run")
    if far is None:   # the last good Baja grid, if it still reaches a day ahead (it keeps its own frame times)
        lg = last_good(now); fo = lg and lg[1].get("far")
        if fo and dt.datetime.fromisoformat(fo["t"][-1]) > now + dt.timedelta(hours=24): far = fo; print(f"wind, Baja: kept the last good grid ({lg[0]})")
    ex.shutdown(wait=False, cancel_futures=True)
    wsrc = wbuilt = None
    try:
        PHASE = "waiting on the wave model (WaveWatch III)"
        print(f"waves: asking WaveWatch III ({T0 + DEADLINE - WAVES_KEEP_S - time.time():.0f} s left for it before the deadline)")
        grid = ww3(frames)
        PHASE = "packing and writing"; print(f"waves: done asking ({time.time() - t_start:.0f} s)")
        if grid:
            wv = waves(grid, frames, pts, out["w"])
            out["p"] = ["".join(ch(v, 2) for v in row) for row in wv[0]]
            out["q"] = ["".join("!" if d is None else ALPHA[round(d / 4) % 90] for d in row) for row in wv[1]]
            if far is not None and far["t"][0] == frames[0].isoformat(timespec="seconds"):
                fw = waves(grid, frames, fpts, far["w"])
                far["p"] = ["".join(ch(v, 2) for v in row) for row in fw[0]]
                far["q"] = ["".join("!" if d is None else ALPHA[round(d / 4) % 90] for d in row) for row in fw[1]]
            wsrc = "NOAA WaveWatch III (global, 0.5°), from PacIOOS ERDDAP"; wbuilt = now.isoformat(timespec="seconds")
            print(f"waves: period and direction at {sum(c != '!' for c in out['p'][0])} points in the first frame")
            try:   # for the runs when the server doesn't answer
                os.makedirs("in", exist_ok=True)
                json.dump({"wbuilt": wbuilt, "t": [f.isoformat(timespec="seconds") for f in frames], "p": out["p"], "q": out["q"],
                           "far": {"t": far["t"], "p": far["p"], "q": far["q"]} if far is not None and "p" in far else None}, open(WAVES_LAST, "w"), separators=(",", ":"))
            except Exception as e:  # noqa: BLE001
                print(f"waves: couldn't save a copy ({e})")
        else:
            k = kept_waves([f.isoformat(timespec="seconds") for f in frames], len(pts), now,
                           far["t"] if far is not None and "p" not in far else None, len(fpts))
            if k:
                out["p"], out["q"] = k["p"], k["q"]
                if k["far"]: far["p"], far["q"] = k["far"]
                wsrc = f"NOAA WaveWatch III (global, 0.5°), from PacIOOS ERDDAP; kept from {k['wbuilt'][:16]}Z (no answer this run)"; wbuilt = k["wbuilt"]
                print(f"::warning::WaveWatch III didn't answer; kept the {k['src']}'s wave period and direction from {k['wbuilt']}")
            else: print(f"::warning::Wave period and direction unavailable (WaveWatch III, and no copy under {WAVES_KEEP_H} hours old); wind.json goes out without them")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Wave period and direction failed ({e}); wind.json goes out without them")
    # drop frames past the end of the forecast (no wind anywhere)
    keep = [i for i in range(len(frames)) if sum(c != "!" for c in out["s"][i]) > .5 * len(pts)]
    frames = [frames[i] for i in keep]; out = {k: [v[i] for i in keep] for k, v in out.items()}
    if far is not None and far["t"][0] == t0.isoformat(timespec="seconds"):
        fk = [i for i in range(len(far["t"])) if sum(c != "!" for c in far["s"][i]) > .3 * len(fpts)]
        far = {**{k: v for k, v in far.items() if not isinstance(v, list)}, "t": [far["t"][i] for i in fk], **{k: [far[k][i] for i in fk] for k in far if isinstance(far[k], list) and k != "t"}}
    res = {"built": now.isoformat(timespec="seconds"), "src": "National Weather Service gridded forecast (NDFD)",
           **({"wsrc": wsrc, "wbuilt": wbuilt} if wsrc else {}), **({"up": up} if up else {}),
           "lat0": LAT0, "lon0": LON0, "res": RES, "nx": NX, "ny": NY, "t": [f.isoformat(timespec="seconds") for f in frames], **out,
           **({"far": far} if far else {})}
    with _write:   # (the deadline's fallback can't start once this has: it waits, and this ends the process)
        save(OUT, res)
        os.makedirs("in", exist_ok=True); save(LAST, res)
        if os.environ.get("SFC_HARBOR_WEATHER") == "1":
            try:
                from harbor_weather import stage
                stage(res, recs)
            except Exception as exc:
                print(f"::warning::Harbor forecast unavailable ({type(exc).__name__})")
        sea = sum(c != "!" for c in out["w"][0]); top = max(ALPHA.index(c) for s_ in out["s"] for c in s_ if c != "!")
        print(f"wind.json: {NX}x{NY} grid, {len(frames)} frames to {frames[-1]:%a %H:%M} UTC, waves at {sea} points, "
              f"strongest sustained wind {top} kn{f', Baja {FAR[4]}x{FAR[3]}, {len(far[chr(116)])} frames' if far else ', no Baja grid'}, "
              f"{os.path.getsize(OUT) // 1024} KB, {time.time() - t_start:.0f} s")
        sys.stdout.flush(); os._exit(0)   # (os._exit skips the flush: without it the build log loses every line above)


if __name__ == "__main__":
    main()
