"""Today's temperatures from one satellite crossing (a "pass"), for the map's Temps day list: ../web/data/daypass.json (Dec 23, 2026; the
spec's "Same-day temperature passes: the requirement", approved by Kyle Dec 22). OFF unless SFC_DAY_PASS=1.

The full-day map arrives late in the evening or the next morning; one pass is posted 1 to 2.5 hours after it was taken. It has holes
where there was cloud, and they stay holes: nothing here is filled from another pass, day or map.

The data: GHRSST NOAA/STAR ACSPO VIIRS NOAA-20 L3U v2.80, made by NOAA/STAR and kept by NASA's PO.DAAC: the same maker, grid (0.02 degree)
and packing as the sharp daily map, so l3s_nasa.py's box, login and downloader are used as they are. NASA open data, free for commercial
use. Credit: CREDIT.

Each build that isn't buoys-only asks NASA's catalog once (no login) and downloads the passes it hasn't seen, under 1 MB each, 4 to 7 a
day. NASA cuts the files every 10 minutes, so a crossing can come in two: files that follow each other within JOIN_MIN are one pass
(NOAA-20's next crossing is 100 minutes later). Each is kept in in/daypass/ until its pass is MAX_AGE_H old. The one published is the
newest that
  - saw at least MIN_SHARE of the chart's water with top-quality readings (all others are left out), 46 to 82 F;
  - reads within MAX_OFF_F of the buoys near its own time (the middle difference of at least MIN_BUOYS), from the buoy readings fetch.py
    and now.py already download: no request of its own;
  - contains only observations under MAX_AGE_H old from one Pacific date later than the newest full-day map in app.json.
Age and coverage are checked again on each build. The published time is the median observation time of the displayed cells.
With none, or with the switch off, the file says {"pass": null}: the app then has no such choice, and an older copy saved on a phone
can't stand in for it. NASA failing keeps the pass in hand until it is too old. Nothing here can fail the build.

    SFC_DAY_PASS=1 python3 day_pass.py     after now.py; needs h5py, which it installs itself when there is a pass to read
"""
import base64, datetime as dt, json, os, re, statistics, sys, tempfile, urllib.parse, urllib.request
from http.client import IncompleteRead
from zoneinfo import ZoneInfo
import numpy as np
from big_cfg import LON0, LAT0, LON1, LAT1, RES, cell, F
import l3s_nasa as N, pace, polite; polite.install()   # NASA requests: our user agent with the contact, and counted (polite.py)

SWITCH, COLLECTION, SAT = "SFC_DAY_PASS", "C2147488020-POCLOUD", "NOAA-20"
CREDIT = "NOAA/STAR, NASA PO.DAAC"
NAME = re.compile(r"(\d{14})-STAR-L3U_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2\.80-v02\.0-fv01\.0")
MAX_AGE_H, MIN_SHARE = 24, 0.20
F_MIN, F_MAX, ODD_SHARE = 46.0, 82.0, 0.01     # a reading outside is dropped; more than 1% of them outside refuses the pass
MIN_BUOYS, MAX_OFF_F, BUOY_MIN = 3, 2.0, 60    # buoys read within an hour of the pass
JOIN_MIN, SCRAP = 11, 0.01                     # two files of one crossing; a file that saw less than this share isn't kept
BUDGET_S, MAX_NEW, MAX_TRIES = 100, 8, 3       # seconds for NASA; downloads a build; a damaged or missing file is asked for this often
MAX_GONE = 2                                   # files NASA fails on before it is left alone until the next build
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "web", "data")
PT, UTC = ZoneInfo("America/Los_Angeles"), dt.timezone.utc
SEA = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "b_sea.npy")).astype(bool)
LAT, LON = N.N_ - N.STEP * np.arange(N.I1 - N.I0 + 1), N.W_ + N.STEP * np.arange(N.J1 - N.J0 + 1)   # the box as NASA sends it, north row first
_near = lambda v, a, n: np.clip(np.rint((v - a) / RES).astype(int), 0, n - 1)
WATER = SEA[np.ix_(_near(LAT, LAT0, SEA.shape[0]), _near(LON, LON0, SEA.shape[1]))]   # the chart's water on that grid
stamp = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
pass_time = lambda name: dt.datetime.strptime(NAME.fullmatch(name)[1], "%Y%m%d%H%M%S").replace(tzinfo=UTC)


def catalog(now, http, clock):
    """The passes over the chart in the last MAX_AGE_H hours: [{name, t, url, updated}], newest first."""
    q = urllib.parse.urlencode({"collection_concept_id": COLLECTION, "bounding_box": f"{LON0},{LAT0},{LON1},{LAT1}",
                                "temporal": f"{pace.iso(now - dt.timedelta(hours=MAX_AGE_H))},", "sort_key": "-start_date", "page_size": 30})
    body = http(urllib.request.Request(f"{N.CMR}?{q}", headers={"User-Agent": polite.UA}), clock.left(30)).read(5_000_000)
    out = []
    try:
        for it in json.loads(body)["items"]:
            u = it["umm"]; name = u["GranuleUR"]
            url = next((r["URL"] for r in u.get("RelatedUrls", []) if r["URL"].startswith("https://opendap.earthdata.nasa.gov/") and r["URL"].endswith(name)), None)
            if NAME.fullmatch(name) and url and now - dt.timedelta(hours=MAX_AGE_H) < pass_time(name) <= now:
                out.append({"name": name, "t": pass_time(name), "url": url, "updated": max(p["Date"] for p in u["ProviderDates"])})
    except (ValueError, KeyError, TypeError) as e:
        raise N.NasaError(f"NASA's catalog answered with something unreadable ({type(e).__name__})") from None
    return sorted(out, key=lambda e: e["t"], reverse=True)


def box_url(url):
    """Request the L3U time offsets on the same slice as the temperatures."""
    offsets = f";/sst_dtime[0:1:0][{N.I0}:1:{N.I1}][{N.J0}:1:{N.J1}]"
    return N.box_url(url) + urllib.parse.quote(offsets, safe="")


def time_offsets(f, s):
    """GHRSST offsets are seconds relative to the file's time coordinate. Mask before unpacking."""
    if "sst_dtime" not in f:
        # A plain single-time grid can have just the scalar coordinate. Never infer
        # zero offsets for a tagged product or a grid that declares an offset field.
        if getattr(f, "attrs", {}) or any("sst_dtime" in str(N._one(s, k, "")) for k in ("coordinates", "ancillary_variables")):
            raise N.NasaError("missing observation times")
        return 0.
    d = f["sst_dtime"]
    units = str(N._one(d, "units", "")).strip().lower()
    a = np.asarray(d[...], float)
    if units not in ("s", "second", "seconds") or a.shape not in (WATER.shape, (1, *WATER.shape)):
        raise N.NasaError("unexpected observation time units or grid")
    a = a.reshape(WATER.shape)
    for key in ("_FillValue", "missing_value"):
        missing = N._one(d, key)
        if missing is not None: a[a == missing] = np.nan
    return a * float(N._one(d, "scale_factor", 1)) + float(N._one(d, "add_offset", 0))


def read_pass(path, t):
    """A pass's box -> F and UTC epoch seconds, north row first, NaN where the satellite had no top-quality reading of the chart's water. Anything not as the
    contract says is an error, never a guess."""
    import h5py
    try:
        with h5py.File(path, "r") as f:
            la, lo, tm = (np.asarray(f[k][...], float).reshape(-1) for k in ("lat", "lon", "time"))
            s, q = f["sea_surface_temperature"], f["quality_level"]
            unit, scale, off, fill = str(N._one(s, "units", "")).lower(), N._one(s, "scale_factor"), N._one(s, "add_offset"), N._one(s, "_FillValue")
            tunit, raw, ql = str(N._one(f["time"], "units", "")), np.asarray(s[...]), np.asarray(q[...]).astype(int)
            offsets = time_offsets(f, s)
    except (N.TimesUp, N.NasaError): raise
    except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged or different file
        raise N.Damaged(f"unreadable file ({type(e).__name__})") from None
    if unit != "kelvin" or None in (scale, off, fill) or not np.issubdtype(raw.dtype, np.integer): raise N.NasaError(f"temperature isn't packed kelvin (units {unit!r})")
    n = len(LAT) * len(LON)
    if len(la) != len(LAT) or len(lo) != len(LON) or raw.size != n or ql.size != n: raise N.NasaError(f"wrong size {raw.shape}")
    if np.abs(la - LAT).max() > 0.002 or np.abs(lo - LON).max() > 0.002: raise N.NasaError("the grid isn't where it should be")
    if not tunit.startswith("seconds since 1981-01-01") or len(tm) != 1: raise N.NasaError(f"unexpected time ({tunit!r})")
    ref = dt.datetime(1981, 1, 1, tzinfo=UTC).timestamp() + tm[0]
    if not np.isfinite(ref) or abs(ref - t.timestamp()) > 20 * 60: raise N.NasaError("the file is for another time")
    raw, ql = raw.reshape(WATER.shape), ql.reshape(WATER.shape)
    if ql.max() > 5: raise N.NasaError(f"unknown quality level {ql.max()}")
    v = np.where((raw != fill) & (ql == 5) & WATER, F(raw * float(scale) + float(off) - 273.15), np.nan); seen = np.isfinite(v)
    odd = seen & ((v < F_MIN) | (v > F_MAX))
    if odd.sum() > ODD_SHARE * seen.sum(): raise N.NasaError(f"temperatures out of range ({np.nanmin(v):.0f} to {np.nanmax(v):.0f} F)")
    observed = ref + offsets
    v[odd | ~np.isfinite(observed)] = np.nan
    return v, observed


share_of = lambda v: float(np.isfinite(v).sum() / WATER.sum())


def buoy_rows(folder):
    """[(station, lat, lon, time, F)] on the chart's water, from the files fetch.py (8 days) and now.py (6 hours) downloaded."""
    import pandas as pd
    out = []
    for name in ("m_buoy.csv", "now_buoy.csv"):
        try:
            d = pd.read_csv(os.path.join(folder, name), skiprows=[1], low_memory=False); d["f"] = F(pd.to_numeric(d.WTMP, errors="coerce")); d["t"] = pd.to_datetime(d.time, utc=True, errors="coerce")
            d = d.dropna(subset=["f", "t"]); d["station"] = d.station.astype(str).str.replace(r"\.0$", "", regex=True)
        except (OSError, ValueError, KeyError, AttributeError): continue
        for s, la, lo, t, f in zip(d.station, d.latitude, d.longitude, d.t, d.f):
            if s.isdigit() and LAT0 < la < LAT1 and LON0 < lo < LON1 and SEA[cell(la, lo)] and 40 < f < 90: out.append((s, float(la), float(lo), t.to_pydatetime(), float(f)))   # (the numbered moorings, as big_model.py)
    return out


def against_buoys(v, t, rows):
    """{station: how far the pass was from it, F} for the buoys read within BUOY_MIN minutes of the pass where it saw the water."""
    best = {}
    for s, la, lo, bt, f in rows:
        gap = abs((bt - t).total_seconds())
        if gap <= BUOY_MIN * 60 and (s not in best or gap < best[s][0]): best[s] = (gap, la, lo, f)
    off = {}
    for s, (_, la, lo, f) in best.items():
        i, j = round((LAT[0] - la) / N.STEP), round((lo - LON[0]) / N.STEP); b = v[max(0, i - 1):i + 2, max(0, j - 1):j + 2]
        if np.isfinite(b).sum() >= 3: off[s] = round(float(np.nanmean(b)) - f, 2)
    return off


def load(folder):
    try:
        st = json.load(open(os.path.join(folder, "status.json"))); return st if isinstance(st, dict) and all(isinstance(x, dict) and "updated" in x and NAME.fullmatch(k) for k, x in st.items()) else {}
    except (OSError, ValueError): return {}


def collect(folder, st, now, env, http, budget):
    """Asks NASA for the passes not seen yet; what each one was goes into `st`, the usable ones into <name>.npz. Raises what stopped it."""
    user, pw, tok = env.get("EARTHDATA_USERNAME", ""), env.get("EARTHDATA_PASSWORD", ""), ""
    try:
        with N.wall(budget):
            if not (user and pw): raise N.NasaError("no Earthdata login set")
            http, clock = http or pace.default_http(), pace.Clock(budget)
            def wanted(e):
                x = st.get(e["name"])
                return x is None or x["updated"] != e["updated"] or 0 < x.get("tries", 0) < MAX_TRIES or (x.get("kept") and (not x.get("timed") or not os.path.exists(os.path.join(folder, e["name"] + ".npz"))))
            todo = [e for e in catalog(now, http, clock) if wanted(e)][:MAX_NEW]
            if not todo: return
            N.ensure_h5py(clock); tok = pace.get_token(user, pw, http, clock)
            gone = 0
            with tempfile.TemporaryDirectory() as tmp:
                for e in todo:
                    p, x = os.path.join(tmp, "p.nc4"), {"updated": e["updated"]}; keep = os.path.join(folder, e["name"] + ".npz"); old = st.get(e["name"], {})
                    try:
                        try: pace.download(box_url(e["url"]), p, tok, http, clock, N.MAX_BYTES)
                        except IncompleteRead: raise N.Damaged("cut off before its end") from None
                        except pace.PaceError as err:   # 401 and 403: our login. 408 and 429: slow down. Any other 4xx is about this one file
                            if re.match(r"NASA answered HTTP 4(?!01|03|08|29)", str(err)): raise N.Damaged(f"listed, but {err}") from None
                            raise
                        v, observed = read_pass(p, e["t"]); x["share"] = round(share_of(v), 4)
                        if share_of(v) >= SCRAP:
                            np.savez_compressed(keep, f=np.round(v, 2).astype("f4"), observed=observed)
                            x.update(kept=True, timed=True)
                        print(f"daypass: {stamp(e['t'])} saw {100 * x['share']:.0f}% of the water")
                    except N.Damaged as err: x["tries"] = (old.get("tries", 0) if old.get("updated") == e["updated"] else 0) + 1; x["why"] = str(err); x.update({k: old[k] for k in ("kept", "share", "off", "timed") if old.get("kept") and os.path.exists(keep) and k in old}); print(f"daypass: {stamp(e['t'])} {err}")   # (a good copy in hand stands)
                    except pace.PaceError as err:   # a server error on this one: the others may do, and it is asked for again next build
                        gone += 1
                        if not str(err).startswith("NASA answered HTTP 5") or gone >= MAX_GONE: raise
                        print(f"daypass: {stamp(e['t'])} {err}"); continue
                    except N.TimesUp: raise
                    except N.NasaError as err: x["why"] = str(err); print(f"daypass: {stamp(e['t'])} refused: {err}")   # for what is in it: asked for again only when NASA posts it again
                    if not x.get("kept") and os.path.exists(keep): os.remove(keep)
                    st[e["name"]] = x
    except Exception as e:  # noqa: BLE001
        raise N.NasaError(N.why(e, user, pw, tok)) from None


def full_day(data):
    '''The newest full-day map's day in app.json, or "".'''
    try: return str(json.load(open(os.path.join(data, "app.json")))["sdays"][-1])[:10]
    except (OSError, ValueError, KeyError, IndexError, TypeError): return ""


def crossings(names):
    """The files, newest first, as crossings: [[name, ...], ...]. Files that follow each other within JOIN_MIN are one."""
    out = []
    for name in sorted(names, reverse=True):
        if out and pass_time(out[-1][-1]) - pass_time(name) <= dt.timedelta(minutes=JOIN_MIN): out[-1].append(name)
        else: out.append([name])
    return out


def pacific_days(now, last_full):
    """Local midnights can be 23 or 25 hours apart. Measure age in UTC."""
    cutoff = now.timestamp() - MAX_AGE_H * 3600
    day = now.astimezone(PT).date()
    while day.isoformat() > last_full:
        start = dt.datetime.combine(day, dt.time.min, PT)
        yield day.isoformat(), start.timestamp(), (start + dt.timedelta(days=1)).timestamp()
        if start.timestamp() <= cutoff: break
        day -= dt.timedelta(days=1)


def checked_parts(files, st, rows, day, start, end, cutoff, now):
    """Check each piece against its own buoys. Reuse evidence only for the same time slice."""
    parts = {}
    for name, (v, times) in files.items():
        keep = np.isfinite(v) & (times > cutoff) & (times <= now) & (times >= start) & (times < end)
        if not keep.any(): continue
        values = np.where(keep, v, np.nan)
        used = np.broadcast_to(times, v.shape)[keep]
        t = dt.datetime.fromtimestamp(float(np.median(used)), UTC)
        # For a fixed file each selection is a contiguous interval of observation times.
        key = [float(used.min()), float(used.max())]
        cache = st[name].setdefault("off", {})
        previous = cache.get(day, {})
        off = previous["values"].copy() if previous.get("range") == key else {}
        off.update(against_buoys(values, t, rows))
        cache[day] = {"range": key, "values": off}
        if off and abs(statistics.median(off.values())) > MAX_OFF_F:
            print(f"daypass: {stamp(t)} left out: {statistics.median(off.values()):+.1f} F from the {len(off)} buoys")
            continue
        parts[name] = values, times, off
    return parts


def choose(folder, st, now, rows, last_full):
    """Newest qualifying crossing, considering each Pacific date separately."""
    cutoff = now.timestamp() - MAX_AGE_H * 3600
    for names in crossings(k for k, x in st.items() if x.get("kept")):
        files = {}
        for name in names:
            kept = os.path.join(folder, name + ".npz")
            try:
                with np.load(kept) as z:
                    v, times = z["f"].astype(float), z["observed"].astype(float)
                if v.shape != WATER.shape or times.shape not in ((), WATER.shape): raise ValueError("size")
                files[name] = v, times
            except Exception as e:  # noqa: BLE001 - a damaged copy: fetched again next build
                print(f"daypass: the kept copy of {stamp(pass_time(name))} can't be read ({type(e).__name__})")
                if os.path.exists(kept): os.remove(kept)
        # Single-time grids have no finer timing evidence. Retire their crossing as a unit.
        if any(times.ndim == 0 and times <= cutoff for _, times in files.values()): continue
        for day, start, end in pacific_days(now, last_full):
            parts = checked_parts(files, st, rows, day, start, end, cutoff, now.timestamp())
            if not parts: continue
            main = max(parts, key=lambda k: share_of(parts[k][0]))
            v, times, primary = parts[main]
            off = {}
            for values, observed, checks in parts.values():
                holes = np.isnan(v)
                times = np.where(holes, observed, times)
                v = np.where(holes, values, v)
                off.update(checks)
            if share_of(v) < MIN_SHARE: continue
            t = dt.datetime.fromtimestamp(float(np.median(times[np.isfinite(v)])), UTC)
            off.update(primary)
            if len(off) < MIN_BUOYS: print(f"daypass: {stamp(t)} waits: only {len(off)} buoys to check it with"); continue
            mid = round(statistics.median(off.values()), 2)
            if abs(mid) > MAX_OFF_F: continue
            q = np.where(np.isnan(v), 255, np.clip(np.rint((v - 45) / 0.16), 0, 254)).astype("u1")[::-1]   # big_export.py's T16, south row first
            return {"sat": SAT, "t": stamp(t), "day": day, "seen": round(100 * share_of(v)), "buoys": {"n": len(off), "mid": mid}, "credit": CREDIT,
                    "grid": {"lat0": round(float(LAT[-1]), 4), "lon0": round(float(LON[0]), 4), "res": N.STEP, "nx": len(LON), "ny": len(LAT)}, "t16": "t16:" + base64.b64encode(q.tobytes()).decode()}
    return None


def run(now=None, env=None, http=None, budget=BUDGET_S):
    """One build: always writes daypass.json, never raises, returns 0."""
    env = os.environ if env is None else env; now = now or dt.datetime.now(UTC); got = None
    try:
        if env.get(SWITCH, "0") != "1": print(f"daypass: off ({SWITCH} is not 1)")
        else:
            folder = os.path.join(HERE, "in", "daypass"); os.makedirs(folder, exist_ok=True); st = load(folder)
            try: collect(folder, st, now, env, http, budget)
            except N.NasaError as e: print(f"::warning::Same-day pass: NASA wasn't any help ({e}); a pass in hand stands until it is {MAX_AGE_H} hours old")
            for k in [k for k in st if not now - dt.timedelta(hours=MAX_AGE_H, minutes=JOIN_MIN) < pass_time(k) <= now]: del st[k]   # (a crossing's first half stays as long as its second)
            for f in os.listdir(folder):
                if f.endswith(".npz") and not st.get(f[:-4], {}).get("kept"): os.remove(os.path.join(folder, f))
            got = choose(folder, st, now, buoy_rows(os.path.join(HERE, "in")) if any(x.get("kept") for x in st.values()) else [], full_day(DATA))
            json.dump(st, open(os.path.join(folder, "status.json"), "w"), indent=1)
            print(f"daypass: {got['t']}, {got['seen']}% of the water, {got['buoys']['mid']:+.1f} F from {got['buoys']['n']} buoys" if got else "daypass: no pass to show this build")
    except Exception as e:  # noqa: BLE001 - one extra choice on the map never costs the build
        got = None; print(f"::warning::Same-day pass: left out this build ({type(e).__name__})")
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "daypass.json"), "w") as f: json.dump({"v": 1, "built": stamp(now), "pass": got}, f, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    sys.exit(run())
