"""One small file per past day, for the Log book's "Fill in past catches" (Kyle, Dec 22, 2026; the spec's section of that name;
plans/past-days.md). A phone downloads the file for a catch's date and works out the reading itself, so a catch's place is never
sent anywhere, and phones never ask NOAA.

  python3 past_days.py ROOT [--kept IN BUOYS] [--today YYYY-MM-DD]      exit 3: a kind of data has stopped, or a file is damaged

Dec 26, 2026: it asks nobody for anything. The files are made from what the hourly build already downloaded and keeps between runs
(class Kept): the last 6 days of NASA's MUR map (IN/m_mur.csv), 9 days of every buoy (BUOYS/store.json.gz, ndbc_all.py) and 48 days of
hourly radar (IN/hfr_*.npz, forecast_currents.py). A date must be written before it leaves those copies, so a stop is reported early,
and a look counts as of the day the copy was made, not the day it is read.
--server [--max-requests N] is the old way, NOAA's West Coast server, whose robots.txt bars programs from these requests: no workflow
uses it, and it is only for the dates before the copies begin, should NOAA allow it.

ROOT/index.json      {"v":1, "built", "from", "to", "curFrom", "have":[[first,last],...], "pend":[days that may still get more], "last":{part: its newest date},
                      "hard": {part: [[first,last],...]} (requests that failed: asked for in halves, after everything else)}
ROOT/YYYY/YYYY-MM-DD.json.gz   one Pacific date, gzipped (the app unpacks it, as it does the depth tiles): {"v":1, "day",
  "t0" (hour, seconds since 1970, 1 h before midnight), "nh" (hours), "pend":[parts that may still get more], and
  "sst": NASA's MUR map of that date, every other cell (0.02 degrees), tenths of a degree F, 0 = land or none, each row as differences
  "cur2", "cur6": NOAA/Scripps shore radar, the 2 km and the 6 km map: m = one bit per cell, 1 when it has a reading in any hour; u and v =
         those cells in order, each hour's in turn, whole cm/s as signed bytes (-128 = none)
  "obs": buoys and shore stations, [[id, name, lat, lon, [[hour index, minutes from t0, dir, kn, gust kn] ...], [[..., ft, s, dir] ...], [[..., F] ...]]]
  "asked": {part: how old the date was at its last good answer}, "tries": {part: [days with an empty answer, days with one that couldn't be used, last day]}   (for this script)}

A part is null only when there is no record we can get. Temperature and buoys: the server answered properly on two days, SETTLE days on, holds
later dates, and has nothing for this one. Radar: its server has dropped the day. An outage, a late post or a broken map is never "no
record": the part stays out and in "pend". (From the kept copies nothing is ever called "no record", but radar over RADAR_KEEPS days old.) A date is looked at from READY days on and once more REDO days on (late readings; NASA's finished
map), and that look counts only when the server's data runs past the end of the date. A second look adds and improves; it takes a
reading away only when NOAA has withdrawn it or the checks, with the hours after it, throw it out. No forecast and no ocean model.

Politeness, with --server: at most --max-requests a run (default 12), one at a time with PAUSE seconds between. A dataset that fails is left alone for the rest
of the run; a server that refuses (403, 429, 503) or fails three times is left alone altogether. The radar's server keeps about 91 days,
so its days about to expire are asked first.
"""
import base64, datetime as dt, gzip, io, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request, warnings, zlib
from zoneinfo import ZoneInfo
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np, pandas as pd
import ndbc_all
from big_cfg import LON0, LAT0, LON1, LAT1
from numpy.lib.stride_tricks import sliding_window_view
from scipy.io import netcdf_file

SERVER = "https://coastwatch.pfeg.noaa.gov/erddap"
FIRST = dt.date(2022, 1, 1)      # temperature, wind and waves from here
RADAR_KEEPS = 89                 # days back that are safely whole on the radar's server (it keeps about 91)
STALE = 7                        # days without a new date before the job says so (a red run, which GitHub emails)
KEPT_STALE = {"sst": 4, "obs": 5}   # sooner from the kept copies: they hold temperature for 6 days and the buoys for 9, and a date is written when it is 2 days old
GAPS_DAYS = 7                    # and how long a date waits for a station whose own file failed
READY, REDO, SETTLE = 2, 5, 10   # a date is asked for READY days on, once more REDO days on; a part still absent after SETTLE days may be settled as none
AGAIN = 15                       # days between looks for radar that is still missing or thin after that, while its server has the day
EMPTY_TRIES, BAD_TRIES = 2, 5    # days with an empty answer, or with one that can't be used, before temperature or buoys are given up as none
PAD = 6 * 3600                   # buoy readings asked for on both sides of a date, so its first and last hours are checked like the rest
PAUSE = float(os.environ.get("SFC_PAST_PAUSE", "3"))
LA, UTC = ZoneInfo("America/Los_Angeles"), dt.timezone.utc
SST_LA, SST_LO, SST_STEP = (29.90, 34.50), (-120.60, -115.40), 2
RADAR = {"cur2": ("ucsdHfrW2", (32.40, 33.62), (-118.70, -117.05)), "cur6": ("ucsdHfrW6", (30.30, 34.50), (-120.60, -115.80))}   # as currents.py
CELLS = {"cur2": 400, "cur6": 600}   # an hour with fewer cells isn't a whole map (Sep 23 to Dec 21, 2026: typically about 1,200 and 1,400)
OBS_LA, OBS_LO = (29.9, 34.7), (-121.0, -115.4)
SKIP = {"SDBC1", "OHBC1", "TIXC1"}   # as now.py: tide gauges and a harbor channel station
LIMITS = {"WVHT": (0.05, 12.0), "DPD": (2, 28), "MWD": (0, 360), "WSPD": (0, 40), "GST": (0, 50), "WD": (0, 360), "WTMP": (7, 32)}   # as now.py
RADAR_MIN_HOURS = 0.75           # of a day's hours, or the day is asked again until it settles
MUR_STEP = .02                   # degrees between the kept map's cells: every other one of MUR's, as in the files
RUN_DAYS = {"sst": 31, "obs": 31, "cur2": 10, "cur6": 10}   # the longest run of dates one request asks for
PARTS = ("sst", "cur2", "cur6", "obs")


class Refused(RuntimeError): pass


class Client:
    """One request at a time, a pause between, a cap a run. A dataset that failed isn't asked again this run; nor is the server once it refuses."""
    def __init__(self, cap): self.left, self.dead, self.n, self.fails, self.since = cap, set(), 0, 0, 0
    def off(self, ds): return self.left <= 0 or ds in self.dead or "all" in self.dead
    def fail(self, ds, why, all_=False):
        self.fails += 1; self.dead.add("all" if all_ or self.fails >= 3 else ds); raise Refused(why) from None
    def get(self, ds, url, timeout=300, tries=3):
        """The answer, or None when the server says it has no data for a time it does cover. Everything else is Refused: nothing is known."""
        if self.off(ds): raise Refused("not asked: no requests left, or it failed earlier this run")
        if tries == 3: self.since = 0      # when the server turned the start of the request away: where its answer begins
        if self.n: time.sleep(PAUSE)
        self.left -= 1; self.n += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": polite.UA}), timeout=timeout) as r: return r.read()
        except urllib.error.HTTPError as e:
            why = e.read().decode("utf-8", "replace") if e.code == 404 else ""
            if "no matching results" not in why: self.fail(ds, f"HTTP {e.code} {why[:120]}", e.code in (403, 429, 503))     # a 404 can be an outage: "unknown datasetID"
            if "Query error" not in why: return None
            # ERDDAP turns a whole request away when it starts before its oldest map or ends after its newest: ask for the part it has
            old = re.search(r"less than the axis minimum=(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)", why); late = url
            if old and "Start" in why:
                self.since = -(-secs(old[1]) // 3600) * 3600; late = re.sub(r"(%5B\()\d{4}-[^)]*(\):1:)", lambda m: m[1] + iso(self.since) + m[2], url)
            elif "greater than the axis maximum" in why: late = re.sub(r"(%5B\(\d{4}-[^)]*\):1:)\([^)]*\)", r"\1(last)", url)
            if late == url or tries < 2: raise Refused("those dates aren't on the server")
            return self.get(ds, late, timeout, tries - 1)
        except Exception as e:  # noqa: BLE001
            self.fail(ds, str(e)[:200])


class Kept:
    """What the hourly build keeps between runs, read from disk: no request to anyone. A copy that is missing, damaged or not what it should be is Refused, so nothing is known."""
    left, n, since = 0, 0, 0
    def __init__(self, feeds, buoys): self.feeds, self.buoys, self.dead, self.got, self.gaps = feeds, buoys, set(), {}, []
    def off(self, ds): return False
    def read(self, p):
        """(what get_*() works from, the first and the last time it covers), read once a run."""
        if p not in self.got:
            try: self.got[p] = self.sst() if p == "sst" else self.obs() if p == "obs" else self.radar(p)
            except Exception as e:  # noqa: BLE001
                self.got[p] = Refused(f"no usable copy: {type(e).__name__}: {str(e)[:150]}")
        if isinstance(self.got[p], Refused): raise self.got[p]
        return self.got[p]
    def days(self, p, days):
        """Those of `days` the copy covers: a buoy or radar date from its first hour on, a temperature map when it is one of its days or between them."""
        try: _, a, b = self.read(p)
        except Refused as e: print(f"::warning::past days, {p}: {e}"); return []
        return [d for d in days if (a <= mur_time(d) <= b if p == "sst" else a <= span(d)[0] <= b)]
    def whole(self, day):
        """The copies give every part of this date in full: a damaged file can be made again without losing any of it."""
        if not all(self.days(p, [day]) for p in PARTS) or self.gaps: return False
        try: x = {p: (get_radar(self, [day], p) if p in RADAR else {"sst": get_sst, "obs": get_obs}[p](self, [day]))[0].get(day) for p in PARTS}
        except Exception as e: print(f"::warning::past days, {day}: {type(e).__name__}: {e}"); return False  # noqa: BLE001
        return all(x.values()) and all(whole({**x, "nh": span(day)[1]}, p) for p in PARTS)
    def look(self, p, day):
        """How old the date was when this copy was made, by the newest thing in it (a map of the temperature comes a day later): looking again at a copy that has stopped is not a second look."""
        n = (dt.datetime.fromtimestamp(self.read(p)[2], LA).date() - day).days + (p == "sst")
        return min(n, REDO - 1) if p == "obs" and self.gaps and n < GAPS_DAYS else n      # a station's own file failed, and the build asks for it again: the date waits
    def sst(self):
        """The build's MUR days (fetch.py's m_mur: NASA's own files, else NOAA's copy of them)."""
        f = next((x for x in (os.path.join(self.feeds, "m_mur" + e) for e in (".csv", ".last")) if os.path.exists(x)), None)
        if not f: raise FileNotFoundError("m_mur.csv")
        with open(f) as h: head = [h.readline().strip() for _ in range(2)]
        if head != ["time,latitude,longitude,analysed_sst", "UTC,degrees_north,degrees_east,degree_C"]: raise ValueError(f"other columns or units: {head}")
        d = pd.read_csv(f, skiprows=[1]); t = np.array([secs(x) for x in sorted(d.time.unique())]); la, lo = (np.sort(d[c].unique()) for c in ("latitude", "longitude"))
        if len(d) != len(t) * len(la) * len(lo): raise ValueError("not a whole grid")
        if abs(regular(la, "latitude") - MUR_STEP) > 1e-4 or abs(regular(lo, "longitude") - MUR_STEP) > 1e-4 or (t % 86400 != 9 * 3600).any(): raise ValueError("not MUR's grid and hour")
        v = d.sort_values(["time", "latitude", "longitude"]).analysed_sst.to_numpy("f8").reshape(len(t), len(la), len(lo))
        return {"time": t, "latitude": la, "longitude": lo, "analysed_sst": v}, int(t[0]), int(t[-1])
    def radar(self, p):
        """forecast_currents.py's record: whole cm/s, -128 = none, one row an hour from h0. Its hours after the newest map are blank."""
        with np.load(os.path.join(self.feeds, f"hfr_{RADAR[p][0]}.npz")) as z: h0, la, lo, u, v = int(z["h0"]), z["lat"].astype("f8"), z["lon"].astype("f8"), z["u"], z["v"]
        if u.dtype != np.int8 or v.dtype != np.int8 or u.shape != v.shape or u.shape[1:] != (len(la) * len(lo),): raise ValueError("not the record it should be")
        U, V = (np.where(x == -128, np.nan, x / 100).reshape(-1, len(la), len(lo)) for x in (u, v)); some = np.where((np.isfinite(U) & np.isfinite(V)).any((1, 2)))[0]
        if not len(some): raise ValueError("an empty record")
        n = int(some[-1]) + 1; t = (h0 + np.arange(n)) * 3600
        return {"time": t, "latitude": la, "longitude": lo, "water_u": U[:n], "water_v": V[:n]}, int(t[0]), int(t[-1])
    def obs(self):
        """ndbc_all.py's store: {station: {minute since 1970: [values]}}, whole from the hour `from` on, less what it has let go since
        (ndbc_all.KEEP_D days; its four wind stations go back farther, so they don't say)."""
        with gzip.open(os.path.join(self.buoys, "store.json.gz"), "rt") as f: s = json.load(f)
        if s["v"] != 1 or s["from"] is None: raise ValueError("a store of another kind, or without its history")
        rows = [(x[0], x[1], x[3], x[2], int(m) * 60, *v) for x in s["list"]["st"] for m, v in s["rows"].get(x[0], {}).items()]
        d = pd.DataFrame(rows, columns=["station", "station_name", "longitude", "latitude", "t", *("WD" if c == "WDIR" else c for c in ndbc_all.COLS)])
        if d.empty: raise ValueError("no readings")
        self.gaps = s.get("gaps") or []
        return d, max(int(s["from"]) * 3600, int(d.t[~d.station.isin(ndbc_all.WIND)].min())), int(d.t.max())


# ---------- dates ----------
def span(day):
    """(t0, nh): the hours a Pacific date's file holds, one before midnight to one after the next: 26, or 25 and 27 at the clock changes."""
    a = dt.datetime(day.year, day.month, day.day, tzinfo=LA); n = day + dt.timedelta(days=1); b = dt.datetime(n.year, n.month, n.day, tzinfo=LA)
    a, b = int(a.timestamp()), int(b.timestamp())
    return a - 3600, (b - a) // 3600 + 2

iso = lambda s: dt.datetime.fromtimestamp(s, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
secs = lambda s: int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
mur_time = lambda d: int(dt.datetime(d.year, d.month, d.day, 9, tzinfo=UTC).timestamp())      # MUR's map of a date is centered on 09:00Z, the night before that morning
b64 = lambda a: base64.b64encode(a.tobytes()).decode()


# ---------- the three sources ----------
def nc(raw, names, units):
    """{name: array, NaN for none} of an ERDDAP .nc answer, only if it is one and carries the units asked for."""
    f = netcdf_file(io.BytesIO(raw), mmap=False); out = {}
    for n in names:
        v = f.variables[n]; u = v.units.decode() if isinstance(v.units, bytes) else v.units
        if u != units[n]: raise ValueError(f"{n} in {u!r}, not {units[n]!r}")
        a = np.array(v.data, dtype="f8"); fill = getattr(v, "_FillValue", None)
        if fill is not None: a[np.isclose(a, float(np.asarray(fill).ravel()[0]))] = np.nan
        out[n] = a
    return out

AXES = {"time": "seconds since 1970-01-01T00:00:00Z", "latitude": "degrees_north", "longitude": "degrees_east"}

def regular(a, name):
    d = np.diff(a); s = float(d.mean())
    if not (s > 0 and np.abs(d - s).max() < abs(s) * .02): raise ValueError(f"{name} is not a regular grid")
    return s

def rng(t0, t1, la, lo, step=1): return f"[({iso(t0)}):1:({iso(t1)})][({la[0]}):{step}:({la[1]})][({lo[0]}):{step}:({lo[1]})]"

def griddap(ds, names, r): return f"{SERVER}/griddap/{ds}.nc?" + urllib.parse.quote(",".join(n + r for n in names), safe=",:()")


def inside(g, la, lo, step):
    """The answer covers the box that was asked for."""
    a, o = g["latitude"], g["longitude"]
    if max(abs(a[0] - la[0]), abs(a[-1] - la[1]), abs(o[0] - lo[0]), abs(o[-1] - lo[1])) > 2.5 * step: raise ValueError("another area than asked")


# Each source: ({date: part}, dates it answered with something that can't be used, the newest time in the answer or None).
def get_sst(cl, days):
    at = mur_time
    if isinstance(cl, Kept): g, box = cl.read("sst")[0], ((LAT0, LAT1), (LON0, LON1))
    else:
        raw = cl.get("jplMURSST41", griddap("jplMURSST41", ["analysed_sst"], rng(at(days[0]), at(days[-1]), SST_LA, SST_LO, SST_STEP))); box = SST_LA, SST_LO
        if raw is None: return {}, set(), None
        g = nc(raw, ["time", "latitude", "longitude", "analysed_sst"], {**AXES, "analysed_sst": "degree_C"})
    dy, dx = regular(g["latitude"], "latitude"), regular(g["longitude"], "longitude"); inside(g, *box, max(dy, dx)); out, bad = {}, set()
    for d in days:
        k = np.where(g["time"] == at(d))[0]
        if len(k) != 1: continue
        a = g["analysed_sst"][k[0]]; a = np.where((a < 7) | (a > 32), np.nan, a)
        if np.isfinite(a).mean() < .5: bad.add(d); continue       # about 7 cells in 10 here are sea, and MUR fills every one: fewer is a broken map
        q = np.where(np.isfinite(a), np.round((a * 1.8 + 32) * 10), 0).astype("<i2")
        out[d] = {"src": "mur", "lat0": round(float(g["latitude"][0]), 5), "lon0": round(float(g["longitude"][0]), 5), "dlat": round(dy, 6), "dlon": round(dx, 6),
                  "ny": q.shape[0], "nx": q.shape[1], "n": int((q > 0).sum()), "f10": pack_sst(q)}
    return out, bad, int(g["time"].max())


def clean_radar(U, V):
    """currents.py's checks on each hour: no vector faster than 1.2 m/s, none more than 0.4 m/s off its neighbors' median."""
    nt, ny, nx = U.shape; bad = ~(np.isfinite(U) & np.isfinite(V)) | (np.hypot(U, V) > 1.2); U[bad] = V[bad] = np.nan
    ring = lambda A: np.delete(sliding_window_view(np.pad(A, ((0, 0), (1, 1), (1, 1)), constant_values=np.nan), (3, 3), axis=(1, 2)).reshape(nt, ny, nx, 9), 4, axis=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ru, rv = ring(U), ring(V); wild = (np.isfinite(ru).sum(-1) >= 4) & (np.hypot(U - np.nanmedian(ru, -1), V - np.nanmedian(rv, -1)) > .4)
    U[wild] = V[wild] = np.nan
    return U, V

def pack_radar(part, grid, U, V):
    """A radar part from its hours' maps in m/s (NaN = none), or None when they are empty."""
    U, V = (np.where(np.isfinite(A), np.clip(np.round(A * 100), -127, 127), -128).astype(np.int8) for A in (U, V)); has = U != -128; m = has.any(0)
    return {**grid, "got": int((has.reshape(len(U), -1).sum(1) >= CELLS[part]).sum()), "n": int(has.sum()), "m": b64(np.packbits(m)), "u": b64(U[:, m]), "v": b64(V[:, m])} if m.any() else None

GRID = ("lat0", "lon0", "dlat", "dlon", "ny", "nx")

def unpack_radar(g, nh):
    m = np.unpackbits(np.frombuffer(base64.b64decode(g["m"]), "u1"))[:g["ny"] * g["nx"]].astype(bool).reshape(g["ny"], g["nx"]); out = []
    for k in "uv":
        q = np.frombuffer(base64.b64decode(g[k]), np.int8).reshape(nh, -1); A = np.full((nh,) + m.shape, np.nan); A[:, m] = np.where(q == -128, np.nan, q / 100); out.append(A)
    return out

def get_radar(cl, days, part):
    ds, la, lo = RADAR[part]; t0 = span(days[0])[0]; a, n = span(days[-1])
    if isinstance(cl, Kept): g = cl.read(part)[0]
    else:
        raw = cl.get(ds, griddap(ds, ["water_u", "water_v"], rng(t0, a + (n - 1) * 3600, la, lo)))
        if raw is None: return {}, set(), None
        g = nc(raw, ["time", "latitude", "longitude", "water_u", "water_v"], {**AXES, "water_u": "m s-1", "water_v": "m s-1"})
    dy, dx = regular(g["latitude"], "latitude"), regular(g["longitude"], "longitude"); inside(g, la, lo, max(dy, dx)); tm = {int(t): k for k, t in enumerate(g["time"])}; out, bad = {}, set()
    grid = dict(zip(GRID, (round(float(g["latitude"][0]), 6), round(float(g["longitude"][0]), 6), round(dy, 7), round(dx, 7), *g["water_u"].shape[1:])))
    for d in days:
        s, nh = span(d); U = np.full((nh,) + g["water_u"].shape[1:], np.nan); V = U.copy()
        for h in range(nh):
            k = tm.get(s + h * 3600)
            if k is not None: U[h], V[h] = g["water_u"][k], g["water_v"][k]
        some = np.isfinite(U).any(); clean_radar(U, V); x = pack_radar(part, grid, U, V)
        if x: out[d] = x
        elif some: bad.add(d)      # a map, but nothing in it can be right
    return out, bad, int(g["time"].max())


def clean_obs(d):
    """now.py's checks, for readings with others on both sides: its limits, spikes, stuck sensors, a gust below the wind."""
    for c, (lo, hi) in LIMITS.items(): d[c] = pd.to_numeric(d[c], errors="coerce").where(lambda s: (s >= lo) & (s <= hi))
    d = d[~d.station.isin(SKIP)].sort_values("t"); out = []
    for _, g in d.groupby("station", sort=True):
        g = g.copy()
        for c in ("WTMP", "WVHT"):
            v = g[c].dropna(); x, t = v.to_numpy(), g.t[v.index].to_numpy(); drop = []
            m = pd.Series(x, index=pd.to_datetime(t, unit="s")).rolling("6h", center=True, closed="both").median().to_numpy()      # a quick look: only readings well off it get the full test
            for i in np.where(np.abs(x - m) > 1 if c == "WTMP" else (x > 1.3 * m + .3) | (x < m / 2))[0]:
                o = x[(np.abs(t - t[i]) <= 3 * 3600) & (np.arange(len(x)) != i)]
                if len(o) < 3: continue
                mid = float(np.median(o)); near = [x[k] for k in (i - 1, i + 1) if 0 <= k < len(x) and abs(t[k] - t[i]) <= 5400]
                if (abs(x[i] - mid) > 2) if c == "WTMP" else (x[i] > 2 * mid + 1 and near and all(x[i] > 1.6 * p + .5 for p in near) or x[i] < mid / 3 - .3): drop.append(v.index[i])
            g.loc[drop, c] = np.nan
        for cols, lose in ((["WSPD", "WD"], ["WSPD", "WD", "GST"]), (["WVHT"], ["WVHT", "DPD", "MWD"])):      # the same reading six times running, over 3 hours or more
            v = g.dropna(subset=cols)
            for _, q in v.groupby((v[cols] != v[cols].shift()).any(axis=1).cumsum()):
                x = q[cols[0]].iloc[0]; steps = cols[0] == "WVHT" and round(float(x) * 100) % 10 == 0      # waves sent in 0.1 m steps hold steady for hours
                if len(q) >= 6 and q.t.iloc[-1] - q.t.iloc[0] >= 3 * 3600 and x > 0 and not steps: g.loc[q.index, lose] = np.nan
        g.loc[g.GST < g.WSPD, "GST"] = np.nan; out.append(g)
    return pd.concat(out) if out else d


class Obs(list): """A date's stations; .sent: the hours each one has a line for in this answer, blank or not."""

def short(name, sid=""):
    """A station's plain name, as on the live map (now.py): no number in front, distance, state or buoy number after. Without one, its number."""
    if not isinstance(name, str) or not name.strip(): return str(sid)
    p = [x.strip() for x in str(name).split(" - ")]; n = p[1] if p[0].isdigit() and len(p) > 1 else p[0]
    n = re.sub(r"\s+", " ", re.split(r",|\(|\s\d+ ?NM\b", n)[0]).strip()[:60]
    return n.title() if n.isupper() else n


def ask_obs(cl, t0, t1):
    """The station table from the server, or None."""
    cols = ["station", "station_name", "longitude", "latitude", "time", "WD", "WSPD", "GST", "WVHT", "DPD", "MWD", "WTMP"]
    q = ",".join(cols) + f"&time>={iso(t0 - PAD)}&time<{iso(t1 + PAD)}&latitude>={OBS_LA[0]}&latitude<={OBS_LA[1]}&longitude>={OBS_LO[0]}&longitude<={OBS_LO[1]}"
    raw = cl.get("cwwcNDBCMet", f"{SERVER}/tabledap/cwwcNDBCMet.csv?" + urllib.parse.quote(q, safe=",&=:"))
    if raw is None: return None
    text = raw.decode("utf-8", "replace"); head = text.split("\n", 2)
    if head[0].strip().split(",") != cols: raise ValueError("station table: other columns than asked")
    u = dict(zip(cols, head[1].strip().split(",")))
    if (u["WSPD"], u["GST"], u["WVHT"], u["WTMP"], u["time"]) != ("m s-1", "m s-1", "m", "degree_C", "UTC"): raise ValueError(f"station table: units {u}")
    d = pd.read_csv(io.StringIO(text), skiprows=[1])
    d["t"] = (pd.to_datetime(d.time, utc=True) - pd.Timestamp(0, tz="UTC")).dt.total_seconds().astype("int64")
    return d

def get_obs(cl, days):
    """For each station and hour the reading nearest the hour (within 30 minutes), wind, waves and water each on its own."""
    t0 = span(days[0])[0]; a, n = span(days[-1]); t1 = a + n * 3600
    d = cl.read("obs")[0].copy() if isinstance(cl, Kept) else ask_obs(cl, t0, t1)
    if d is None: return {}, set(), None
    newest = int(d.t.max()); raw = {str(sid): np.sort(g.t.to_numpy()) for sid, g in d.groupby("station")}; d = clean_obs(d); out = {}
    val = lambda x, k=1.0, nd=0: None if not np.isfinite(x) else (round(float(x) * k, nd) if nd else int(round(float(x) * k)))
    def hourly(g, need, s, nh, row, full=None):
        """`full`: a reading that has this too goes before a nearer one that doesn't."""
        ok = np.isfinite(g[need]); both = ok & np.isfinite(g[full]) if full else ok
        if full and both.any() and not both[ok].all():
            a = {x[0]: x for x in hourly({**g, need: np.where(both, g[need], np.nan)}, need, s, nh, row)}; return sorted(({x[0]: x for x in hourly(g, need, s, nh, row)} | a).values())
        t = g["t"][ok]
        if not len(t): return []
        c = s + 3600 * np.arange(nh); k = np.abs(t[None, :] - c[:, None]).argmin(1); near = np.abs(t[k] - c) <= 1800
        at = np.where(ok)[0][k]
        return [[int(h), int(round((g["t"][at[h]] - s) / 60)), *row({n: v[at[h]] for n, v in g.items()})] for h in np.where(near)[0]]
    for day in days:
        s, nh = span(day); part = []; x = d[(d.t >= s - 1800) & (d.t < s + nh * 3600)]
        for sid, all_ in x.groupby("station", sort=True):
            g = {n: all_[n].to_numpy() for n in ["t", *LIMITS]}
            w = hourly(g, "WSPD", s, nh, lambda r: [val(r["WD"]), val(r["WSPD"], 1.94384), val(r["GST"], 1.94384)])
            v = hourly(g, "WVHT", s, nh, lambda r: [val(r["WVHT"], 3.28084, 1), val(r["DPD"]), val(r["MWD"])], "DPD")
            f = hourly(g, "WTMP", s, nh, lambda r: [round(float(r["WTMP"]) * 1.8 + 32, 1)])
            if w or v or f: part.append([str(sid), short(all_.station_name.iloc[-1], sid), round(float(all_.latitude.iloc[-1]), 3), round(float(all_.longitude.iloc[-1]), 3), w, v, f])
        water = [{x[0]: x[2] for x in q[6]} for q in part]      # as now.py: water 7 F or more off the median of every station within 30 nm (2 or more)
        for a, q in enumerate(part):
            by = [water[b] for b, o in enumerate(part) if a != b and water[b] and math.hypot((o[2] - q[2]) * 60, (o[3] - q[3]) * 60 * math.cos(math.radians(q[2]))) <= 30]
            def far(x):
                nb = sorted(w[x[0]] for w in by if x[0] in w); return len(nb) >= 2 and abs(x[2] - nb[len(nb) // 2]) > 7
            q[6] = [x for x in q[6] if not far(x)]
        part = [q for q in part if q[4] or q[5] or q[6]]
        at = s + 3600 * np.arange(nh); sent = {sid: {int(h) for h in np.where(np.abs(t[None, :] - at[:, None]).min(1) <= 1800)[0]} for sid, t in raw.items()}
        if part: out[day] = Obs(part); out[day].sent = sent
    return out, set(), newest


# ---------- the files ----------
def path(root, day): return os.path.join(root, f"{day:%Y}", f"{day:%Y-%m-%d}.json.gz")

def load(root, day):
    """(the day's file, or an empty one; damaged: there is one, but cut short, another date's or not ours)."""
    p = path(root, day)
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f: d = json.load(f)
        if d["v"] == 1 and d["day"] == day.isoformat() and [d["t0"], d["nh"]] == list(span(day)): return d, False
    except FileNotFoundError: return {"v": 1, "day": day.isoformat(), "t0": span(day)[0], "nh": span(day)[1]}, False
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError): pass
    return {"v": 1, "day": day.isoformat(), "t0": span(day)[0], "nh": span(day)[1]}, True

whole = lambda d, p: p not in RADAR or d[p]["got"] >= RADAR_MIN_HOURS * d["nh"]      # enough of the day's hours have a full radar map

def final(d, p, age):
    """Nothing more is coming for this part."""
    if p in d and d[p] is None: return True
    if p in RADAR and age > RADAR_KEEPS: return True
    return p in d and d.get("asked", {}).get(p, -1) >= REDO and whole(d, p)

def wants(d, p, age):
    if age < READY or final(d, p, age) or (p in d and age < REDO): return False
    asked = d.get("asked", {}).get(p, -1)
    return p not in RADAR or age <= SETTLE + 1 or asked <= SETTLE or age - asked >= AGAIN      # radar that stays missing or thin: a few more looks

def unpack_sst(g): return np.cumsum(np.frombuffer(base64.b64decode(g["f10"]), "<i2").reshape(g["ny"], g["nx"]), axis=1).astype("<i2")
def pack_sst(q): return b64(np.diff(q, axis=1, prepend=np.zeros((q.shape[0], 1), "<i2")).astype("<i2"))

def lay_over(old, new):
    """A map of a smaller box over a larger one on the same grid (the server's box was larger than the build's): the new one where it has a cell, the old one around it. None when it doesn't fit."""
    if max(abs(old[k] - new[k]) for k in ("dlat", "dlon")) > 1e-5: return None
    j, i = ((new[a] - old[a]) / old[s] for a, s in (("lat0", "dlat"), ("lon0", "dlon"))); y, x = round(j), round(i)
    if max(abs(j - y), abs(i - x)) > .05 or min(y, x) < 0 or y + new["ny"] > old["ny"] or x + new["nx"] > old["nx"]: return None
    q, n = unpack_sst(old), unpack_sst(new); box = q[y:y + new["ny"], x:x + new["nx"]]
    if (n > 0).sum() < .98 * (box > 0).sum(): return None
    box[n > 0] = n[n > 0]; return {**old, "n": int((q > 0).sum()), "f10": pack_sst(q)}

def better(p, old, new, nh, fill=False):
    """The part to keep: a second look adds and improves, and never takes readings away. `fill` (radar from the kept record, after a full look: its hours aren't corrected later): it only adds."""
    if not old: return new
    if p == "sst": return new if new["n"] >= .98 * old["n"] else lay_over(old, new) or old
    if p == "obs":
        have = {q[0]: q for q in new}
        for o in old:      # an hour this answer has a line for is as this answer says, blank or not; the rest is kept
            keep = [[x for x in a if x[0] not in new.sent.get(o[0], ())] for a in o[4:]]; q = have.get(o[0], [*o[:4], [], [], []])
            was = {tuple(x[:3]): x for x in o[5]}; q[5] = [was.get(tuple(x[:3]), x) if x[3] is None else x for x in q[5]]      # the same wave reading, this time without its period
            q = [*q[:4], *(sorted(({x[0]: x for x in a} | {x[0]: x for x in b}).values()) for a, b in zip(keep, q[4:]))]
            if any(q[4:]): have[o[0]] = q
        return [have[k] for k in sorted(have)]
    if [old[k] for k in GRID] != [new[k] for k in GRID]: return new if new["n"] > old["n"] else old
    a, b = unpack_radar(old, nh), unpack_radar(new, nh); fresh = ~np.isfinite(a[0]) if fill else np.isfinite(b[0])
    return pack_radar(p, {k: new[k] for k in GRID}, *(np.where(fresh, y, x) for x, y in zip(a, b)))

def settle(d, age):
    """What the radar's server has dropped is none; name what may still get more."""
    for p in RADAR:
        if p not in d and age > RADAR_KEEPS: d[p] = None
    d.pop("pend", None); pend = [p for p in PARTS if not final(d, p, age)]
    if pend: d["pend"] = pend

def save(root, d):
    p = path(root, dt.date.fromisoformat(d["day"])); os.makedirs(os.path.dirname(p), exist_ok=True)
    raw = json.dumps(d, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    with open(p + ".tmp", "wb") as f: f.write(gzip.compress(raw, 9, mtime=0))   # mtime=0: the same day makes the same bytes
    os.replace(p + ".tmp", p)

def runs(days, most):
    """Consecutive dates in groups of at most `most`."""
    out = []
    for d in sorted(days):
        if out and d - out[-1][-1] == dt.timedelta(days=1) and len(out[-1]) < most: out[-1].append(d)
        else: out.append([d])
    return out

holds = lambda d: ({p for p in PARTS if d.get(p)}, "pend" in d, {p for p in PARTS if d.get(p) and whole(d, p)})      # what a day has, whether more may come, what it has in full

def stale(root, today, soon={}):
    """What has had no new date for STALE days (`soon`: {part: days} where it is less, and there a single missing date is said too, for three days), and damaged files: a line each. The radar's server drops a day after about 91, so a quiet stop loses days for good."""
    try:
        with open(os.path.join(root, "index.json")) as f: ix = json.load(f)
        last, hurt = ix["last"], ix.get("damaged", [])
    except (OSError, ValueError, KeyError): last, hurt = {}, []
    lim = {p: soon.get(p, STALE) for p in PARTS}; days = {p: [today - dt.timedelta(days=k) for k in range(n, n + 3)] for p, n in soon.items()}
    lost = [f"{p}: nothing for {x}, though there are later dates" for p, v in days.items() for x in v if x >= FIRST and x.isoformat() < (last.get(p) or "") and x.isoformat() not in hurt and not load(root, x)[0].get(p)]
    return lost + [f"{p}: no new date for over {lim[p]} days, the newest is {last.get(p) or 'none'}" for p in PARTS if (last.get(p) or "") < (today - dt.timedelta(days=lim[p])).isoformat()] + [f"{x}: damaged file, put it back from the branch's history" for x in hurt]


def update(root, today, cap=12, kept=None):
    """One run, from the kept copies (a Kept) or, without them, from the server. Returns the number of requests made."""
    for a, _, fs in os.walk(root):
        for f in fs:
            if f.endswith(".tmp"): os.remove(os.path.join(a, f))      # a run cut off while writing
    cl = kept or Client(cap); last = today - dt.timedelta(days=READY); every = [FIRST + dt.timedelta(days=i) for i in range((last - FIRST).days + 1)]
    age = lambda x: (today - x).days; want = {p: [] for p in PARTS}; held, hurt = {}, []
    for day in every:
        d, bad = load(root, day)
        if bad and (not kept.whole(day) if kept else age(day) > RADAR_KEEPS): hurt.append(day); continue      # it can't be made whole again: leave it for a person
        before = json.dumps(d); held[day] = holds(d)
        if any(p in d for p in PARTS):
            settle(d, age(day)); held[day] = holds(d)
            if json.dumps(d) != before: save(root, d)
        for p in PARTS:
            if wants(d, p, age(day)): want[p].append(day)
    try:
        with open(os.path.join(root, "index.json")) as f: hard = {p: [[dt.date.fromisoformat(x) for x in r] for r in v] for p, v in json.load(f).get("hard", {}).items()}
    except (OSError, ValueError, AttributeError): hard = {}
    span_of = lambda a, b: [a + dt.timedelta(days=k) for k in range((b - a).days + 1)]
    hard = {p: [g for r in hard.get(p, []) for g in runs([x for x in span_of(*r) if x in want[p]], 99)] for p in PARTS}; apart = {p: {x for r in hard[p] for x in r} for p in PARTS}
    turn = [PARTS[(k + today.toordinal()) % 4] for k in range(4)]; todo = []      # a different source first each day, so one that keeps failing never blocks the rest
    old = {p: [x for x in want[p] if age(x) > SETTLE + 1 and x not in apart[p]] for p in PARTS}; soon = lambda r: age(r[0]) > RADAR_KEEPS - 14
    radar = sorted(((p, r) for p in turn if p in RADAR for r in runs(old[p], RUN_DAYS[p])), key=lambda x: x[1][0])
    todo += [x for x in radar if soon(x[1])]                                                 # the radar days about to expire,
    for p in turn:
        new = [x for x in want[p] if age(x) <= SETTLE + 1 and x not in apart[p]]
        if new: todo += [(p, r) for r in runs([x for x in span_of(new[0], new[-1]) if x not in apart[p]], 99)]      # the newest dates, in one request a source,
    again = [(p, r) for p in turn if p in RADAR for r in hard[p]]; todo += [x for x in again if soon(x[1])]      # the radar requests that failed before, in halves: those about to expire now (after the newest dates, which they would hold up if they fail again),
    todo += [x for x in radar if not soon(x[1])]                                             # the rest of the radar, oldest first,
    todo += [x for x in again if not soon(x[1])]                                             # the other ones that failed,
    todo += sorted(((p, r) for p in ("sst", "obs") for r in runs(old[p], RUN_DAYS[p])), key=lambda x: x[1][0], reverse=True)   # then back through the years,
    todo += [(p, r) for p in ("sst", "obs") for r in hard[p]]                                # and what failed there
    if kept: hard = {p: [] for p in PARTS}; todo = [(p, days) for p in PARTS if want[p] for days in [kept.days(p, want[p])] if days]      # all of it at once: it costs nobody anything
    def failed(p, r):
        """Next time in halves and after everything else, so one date the server can't serve doesn't hold up the others."""
        if kept: return
        hard[p] = [x for x in hard[p] if x != r] + [x for x in (r[:len(r) // 2], r[len(r) // 2:]) if x]
    for p, days in todo:
        ds = RADAR[p][0] if p in RADAR else {"sst": "jplMURSST41", "obs": "cwwcNDBCMet"}[p]
        if cl.off(ds): continue
        try: got, bad, newest = get_radar(cl, days, p) if p in RADAR else {"sst": get_sst, "obs": get_obs}[p](cl, days)
        except Refused as e:
            print(f"{p} {days[0]} to {days[-1]}: {e}")
            if ds in cl.dead: failed(p, days)      # this request failed; a server that refuses everyone says nothing about it
            continue
        except Exception as e:  # noqa: BLE001   (an answer that isn't what was asked: nothing is kept, a later run asks again)
            print(f"::warning::past days, {p} {days[0]} to {days[-1]}: {type(e).__name__}: {e}"); failed(p, days); continue
        hard[p] = [x for x in hard[p] if x != days]
        top = max([x for x in held if p in held[x][0]] + list(got), default=None)      # the server has moved past every date before this one
        for day in days:
            if day in hurt or day not in held: continue
            d, _ = load(root, day); a = age(day); past = top is not None and top > day and d["t0"] >= cl.since
            if day in got:
                if kept:
                    a = min(a, kept.look(p, day))
                    if p in d and a < d.get("asked", {}).get(p, -1): continue      # an older copy than the one this came from
                d[p] = better(p, d.get(p), got[day], d["nh"], bool(kept) and p in d.get("asked", {})); d.get("tries", {}).pop(p, None)
                if p == "sst" or newest >= d["t0"] + (d["nh"] - 2) * 3600: d.setdefault("asked", {})[p] = a      # the server's data runs past the end of the date: a full look
            elif not kept and (day in bad or past):      # (a copy without a date says nothing about it)
                t = d.setdefault("tries", {}).setdefault(p, [0, 0, ""])
                if t[2] != today.isoformat(): t[day in bad] += 1; t[2] = today.isoformat()      # one a day, however many runs
                if p not in d and p not in RADAR and a > SETTLE and (t[0] >= EMPTY_TRIES or t[1] >= BAD_TRIES): d[p] = None
                if p in RADAR and (day not in bad or t[1] >= BAD_TRIES): d.setdefault("asked", {})[p] = a
            if not d.get("tries", True): del d["tries"]
            settle(d, age(day))
            if any(x in d for x in PARTS): save(root, d); held[day] = holds(d)
        print(f"{p} {days[0]} to {days[-1]}: {len(got)} of {len(days)} days" + (f", {len(bad)} not usable" if bad else ""))
    have = [x for x in every if x in held and held[x][0]]; newest = lambda p: max((x for x in have if p in held[x][2]), default=None)
    cur = [x for x in have if held[x][0] & set(RADAR)]
    ix = {"v": 1, "built": dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"), "from": FIRST.isoformat(), "to": last.isoformat(), "curFrom": cur[0].isoformat() if cur else None,
          "have": [[r[0].isoformat(), r[-1].isoformat()] for r in runs(have, 10 ** 6)], "pend": [x.isoformat() for x in have if held[x][1]],
          "last": {p: newest(p) and newest(p).isoformat() for p in PARTS}, **({"hard": {p: [[x[0].isoformat(), x[-1].isoformat()] for x in v] for p, v in hard.items() if v}} if any(hard.values()) else {}), **({"damaged": [x.isoformat() for x in hurt]} if hurt else {})}
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "index.json.tmp"), "w") as f: json.dump(ix, f, separators=(",", ":"))
    os.replace(os.path.join(root, "index.json.tmp"), os.path.join(root, "index.json"))
    for x in hurt: print(f"::error::Past days: {x} is damaged and too old to make whole again.")
    for p, v in hard.items():
        if v: print(f"::warning::Past days, {p}: {sum(map(len, v))} dates wait for another try after a failed request, from {min(x[0] for x in v)}")
    print(f"past days: {len(have)} of {len(every)} dates on file, {len(cur)} with radar; {cl.n} requests")
    return cl.n


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda k, v: a[a.index(k) + 1] if k in a else v
    if not a or a[0].startswith("-"): print(__doc__); sys.exit(2)
    day = dt.date.fromisoformat(opt("--today", dt.datetime.now(LA).date().isoformat())); here = os.path.dirname(os.path.abspath(__file__)); server = "--server" in a
    k = a.index("--kept") if "--kept" in a else None; dirs = a[k + 1:k + 3] if k is not None else [os.path.join(here, "in"), os.path.join(here, "buoys")]
    update(a[0], day, int(opt("--max-requests", "12")), None if server else Kept(*dirs))
    late = stale(a[0], day, {} if server else KEPT_STALE)
    for x in late: print(f"::error::Past days: {x}")
    sys.exit(3 if late else 0)
