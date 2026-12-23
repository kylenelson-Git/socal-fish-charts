"""One small file per past day, for the Log book's "Fill in past catches" (Kyle, Dec 22, 2026; the spec's section of that name;
plans/past-days.md). A phone downloads the file for a catch's date and works out the reading itself, so a catch's place is never
sent anywhere, and phones never ask NOAA.

  python3 past_days.py ROOT [--max-requests N] [--today YYYY-MM-DD]

ROOT/index.json      {"v":1, "built", "from", "to", "curFrom", "have":[[first,last],...], "pend":[days still missing a part],
                      "last":{part: its newest date}}
ROOT/YYYY/YYYY-MM-DD.json.gz   one Pacific date, gzipped (the app unpacks it, as it does the depth tiles): {"v":1, "day", "t0" (hour, seconds since 1970, 1 h before midnight), "nh" (hours), "pend":[parts], and
  "sst": NASA's MUR map of that date, every other cell (0.02 degrees), tenths of a degree F, 0 = land or none, each row as differences, or null
  "cur": NOAA/Scripps shore radar, [{"name":"2 km"|"6 km", ..., "m","u","v"}]: m = one bit per cell, 1 when it has a reading in any hour; u and v =
  those cells in order, each hour's in turn, whole cm/s as signed bytes (-128 = none), or null
  "obs": buoys and shore stations, [[id, name, lat, lon, [[hour index, minutes from t0, dir, kn, gust kn] ...], [[..., ft, s, dir] ...], [[..., F] ...]]], or null}

A part is null only when it is settled that there is no record: it is older than the source keeps, or still absent SETTLE days on. Until then the
part is left out and named in "pend", so the app neither fills it nor calls it missing. A part already in a file is never replaced by a
poorer download. Measurements only: no forecast and no ocean model.

Politeness: at most --max-requests a run (default 12), one at a time with PAUSE seconds between; a server that refuses once is
left alone for the rest of the run. The radar's server keeps about 91 days, so its oldest missing days are asked first.
"""
import base64, datetime as dt, gzip, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, warnings, zlib
from zoneinfo import ZoneInfo
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.io import netcdf_file

SERVER = "https://coastwatch.pfeg.noaa.gov/erddap"
FIRST = dt.date(2022, 1, 1)      # temperature, wind and waves from here
RADAR_KEEPS = 89                 # days back that are safely whole on the radar's server (it keeps about 91)
STALE = 7                        # days without a new date before the job says so (a red run, which GitHub emails)
READY, SETTLE = 2, 10            # a date is asked for from READY days on; a part still absent after SETTLE days is settled as none
PAUSE = float(os.environ.get("SFC_PAST_PAUSE", "3"))
LA, UTC = ZoneInfo("America/Los_Angeles"), dt.timezone.utc
SST_LA, SST_LO, SST_STEP = (29.90, 34.50), (-120.60, -115.40), 2
RADAR = [("2 km", "ucsdHfrW2", (32.40, 33.62), (-118.70, -117.05)), ("6 km", "ucsdHfrW6", (30.30, 34.50), (-120.60, -115.80))]   # as currents.py
OBS_LA, OBS_LO = (29.9, 34.7), (-121.0, -115.4)
LIMITS = {"WVHT": (0.05, 12.0), "DPD": (2, 28), "MWD": (0, 360), "WSPD": (0, 40), "GST": (0, 50), "WD": (0, 360), "WTMP": (7, 32)}   # as now.py
RADAR_MIN_HOURS = 0.75           # of a day's hours, or the day is asked again until it settles
RUN_DAYS = {"sst": 31, "obs": 31, "cur": 10}   # the longest run of dates one request asks for
PARTS = ("sst", "cur", "obs")


class Refused(RuntimeError): pass


def to_last(url):
    """The same griddap request, its time running to the newest there is: asked past its end, ERDDAP turns the whole request away."""
    return re.sub(r"(%5B\(\d{4}-[^)]*\):1:)\([^)]*\)", r"\1(last)", url)


class Client:
    """One request at a time, a pause between, a cap a run, and no second try at a server that refused."""
    def __init__(self, cap): self.left, self.dead, self.n = cap, False, 0
    def get(self, url, timeout=300):
        if self.dead or self.left <= 0: raise Refused("no more requests this run")
        if self.n: time.sleep(PAUSE)
        self.left -= 1; self.n += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": polite.UA}), timeout=timeout) as r: return r.read()
        except urllib.error.HTTPError as e:
            why = e.read().decode("utf-8", "replace") if e.code == 404 else ""
            if "no matching results" in why:       # ERDDAP's answer when it has no data for those times. Any other 404 ("unknown datasetID") is an outage
                late = to_last(url) if "greater than the axis maximum" in why else url
                return self.get(late, timeout) if late != url else None
            self.dead = True; raise Refused(f"HTTP {e.code}") from None
        except Exception as e:  # noqa: BLE001
            self.dead = True; raise Refused(str(e)[:200]) from None


# ---------- dates ----------
def span(day):
    """(t0, nh): the hours a Pacific date's file holds, one before midnight to one after the next: 26, or 25 and 27 at the clock changes."""
    a = dt.datetime(day.year, day.month, day.day, tzinfo=LA); n = day + dt.timedelta(days=1); b = dt.datetime(n.year, n.month, n.day, tzinfo=LA)
    a, b = int(a.timestamp()), int(b.timestamp())
    return a - 3600, (b - a) // 3600 + 2

iso = lambda s: dt.datetime.fromtimestamp(s, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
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


def get_sst(cl, days):
    """{date: part} for a run of dates. MUR's map of a date is centered on 09:00Z, the night before that morning."""
    at = lambda d: int(dt.datetime(d.year, d.month, d.day, 9, tzinfo=UTC).timestamp())
    raw = cl.get(griddap("jplMURSST41", ["analysed_sst"], rng(at(days[0]), at(days[-1]), SST_LA, SST_LO, SST_STEP)))
    if raw is None: return {}
    g = nc(raw, ["time", "latitude", "longitude", "analysed_sst"], {**AXES, "analysed_sst": "degree_C"})
    dy, dx = regular(g["latitude"], "latitude"), regular(g["longitude"], "longitude"); out = {}
    for d in days:
        k = np.where(g["time"] == at(d))[0]
        if len(k) != 1: continue
        a = g["analysed_sst"][k[0]]; a = np.where((a < 7) | (a > 32), np.nan, a)
        if np.isfinite(a).mean() < .5: continue       # about 7 cells in 10 here are sea, and MUR fills every one: fewer is a broken map
        q = np.where(np.isfinite(a), np.round((a * 1.8 + 32) * 10), 0).astype("<i2")
        out[d] = {"src": "mur", "lat0": round(float(g["latitude"][0]), 5), "lon0": round(float(g["longitude"][0]), 5), "dlat": round(dy, 6), "dlon": round(dx, 6),
                  "ny": q.shape[0], "nx": q.shape[1], "f10": b64(np.diff(q, axis=1, prepend=np.zeros((q.shape[0], 1), "<i2")).astype("<i2"))}
    return out


def clean_radar(U, V):
    """currents.py's checks on each hour: no vector faster than 1.2 m/s, none more than 0.4 m/s off its neighbors' median."""
    nt, ny, nx = U.shape; bad = ~(np.isfinite(U) & np.isfinite(V)) | (np.hypot(U, V) > 1.2); U[bad] = V[bad] = np.nan
    ring = lambda A: np.delete(sliding_window_view(np.pad(A, ((0, 0), (1, 1), (1, 1)), constant_values=np.nan), (3, 3), axis=(1, 2)).reshape(nt, ny, nx, 9), 4, axis=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        ru, rv = ring(U), ring(V); wild = (np.isfinite(ru).sum(-1) >= 4) & (np.hypot(U - np.nanmedian(ru, -1), V - np.nanmedian(rv, -1)) > .4)
    U[wild] = V[wild] = np.nan
    return U, V

def get_radar(cl, days, grid):
    """{date: part} of one radar map for a run of dates; a date's part says how many of its hours have a map ("got")."""
    name, ds, la, lo = grid; t0 = span(days[0])[0]; a, n = span(days[-1])
    raw = cl.get(griddap(ds, ["water_u", "water_v"], rng(t0, a + (n - 1) * 3600, la, lo)))
    if raw is None: return {}
    g = nc(raw, ["time", "latitude", "longitude", "water_u", "water_v"], {**AXES, "water_u": "m s-1", "water_v": "m s-1"})
    dy, dx = regular(g["latitude"], "latitude"), regular(g["longitude"], "longitude"); tm = {int(t): k for k, t in enumerate(g["time"])}; out = {}
    pack = lambda A: b64(np.where(np.isfinite(A), np.clip(np.round(A * 100), -127, 127), -128).astype(np.int8))
    for d in days:
        s, nh = span(d); U = np.full((nh,) + g["water_u"].shape[1:], np.nan); V = U.copy()
        for h in range(nh):
            k = tm.get(s + h * 3600)
            if k is not None: U[h], V[h] = g["water_u"][k], g["water_v"][k]
        clean_radar(U, V); m = np.isfinite(U).any(0); n = np.isfinite(U).reshape(nh, -1).sum(1)
        if not n.max(): continue
        out[d] = {"name": name, "lat0": round(float(g["latitude"][0]), 6), "lon0": round(float(g["longitude"][0]), 6), "dlat": round(dy, 7), "dlon": round(dx, 7),
                  "ny": U.shape[1], "nx": U.shape[2], "got": int((n > .25 * n.max()).sum()), "m": b64(np.packbits(m)), "u": pack(U[:, m]), "v": pack(V[:, m])}
    return out


def get_obs(cl, days):
    """{date: part}: for each station and hour the reading nearest the hour (within 30 minutes), wind, waves and water each on its own."""
    t0 = span(days[0])[0]; a, n = span(days[-1]); t1 = a + n * 3600
    cols = ["station", "station_name", "longitude", "latitude", "time", "WD", "WSPD", "GST", "WVHT", "DPD", "MWD", "WTMP"]
    q = ",".join(cols) + f"&time>={iso(t0 - 1800)}&time<{iso(t1)}&latitude>={OBS_LA[0]}&latitude<={OBS_LA[1]}&longitude>={OBS_LO[0]}&longitude<={OBS_LO[1]}"
    raw = cl.get(f"{SERVER}/tabledap/cwwcNDBCMet.csv?" + urllib.parse.quote(q, safe=",&=:"))
    if raw is None: return {}
    text = raw.decode("utf-8", "replace"); head = text.split("\n", 2)
    if head[0].strip().split(",") != cols: raise ValueError("station table: other columns than asked")
    u = dict(zip(cols, head[1].strip().split(",")))
    if (u["WSPD"], u["GST"], u["WVHT"], u["WTMP"], u["time"]) != ("m s-1", "m s-1", "m", "degree_C", "UTC"): raise ValueError(f"station table: units {u}")
    d = pd.read_csv(io.StringIO(text), skiprows=[1])
    d["t"] = (pd.to_datetime(d.time, utc=True) - pd.Timestamp(0, tz="UTC")).dt.total_seconds().astype("int64")
    for c, (lo, hi) in LIMITS.items(): d[c] = pd.to_numeric(d[c], errors="coerce").where(lambda s: (s >= lo) & (s <= hi))
    d = d.sort_values("t"); out = {}
    val = lambda x, k=1.0, nd=0: None if not np.isfinite(x) else (round(float(x) * k, nd) if nd else int(round(float(x) * k)))
    def hourly(g, need, s, nh, row):
        ok = np.isfinite(g[need]); t = g["t"][ok]
        if not len(t): return []
        c = s + 3600 * np.arange(nh); k = np.abs(t[None, :] - c[:, None]).argmin(1); near = np.abs(t[k] - c) <= 1800
        at = np.where(ok)[0][k]
        return [[int(h), int(round((g["t"][at[h]] - s) / 60)), *row({n: v[at[h]] for n, v in g.items()})] for h in np.where(near)[0]]
    for day in days:
        s, nh = span(day); part = []; x = d[(d.t >= s - 1800) & (d.t < s + nh * 3600)]
        for sid, all_ in x.groupby("station", sort=True):
            g = {n: all_[n].to_numpy() for n in ["t", *LIMITS]}
            w = hourly(g, "WSPD", s, nh, lambda r: [val(r["WD"]), val(r["WSPD"], 1.94384), val(r["GST"], 1.94384)])
            if len(w) >= 12 and len({tuple(r[2:]) for r in w}) == 1: w = []      # one reading all day, to the degree: a stuck sensor
            v = hourly(g, "WVHT", s, nh, lambda r: [val(r["WVHT"], 3.28084, 1), val(r["DPD"]), val(r["MWD"])])
            f = hourly(g, "WTMP", s, nh, lambda r: [round(float(r["WTMP"]) * 1.8 + 32, 1)])
            if w or v or f: part.append([str(sid), re.sub(r"\s+", " ", str(all_.station_name.iloc[0])).strip()[:80], round(float(all_.latitude.iloc[-1]), 3), round(float(all_.longitude.iloc[-1]), 3), w, v, f])
        if part: out[day] = part
    return out


# ---------- the files ----------
def path(root, day): return os.path.join(root, f"{day:%Y}", f"{day:%Y-%m-%d}.json.gz")

def load(root, day):
    """A day's file, or an empty one when it is missing, damaged or another date's."""
    try:
        with gzip.open(path(root, day), "rt", encoding="utf-8") as f: d = json.load(f)
        if d.get("v") == 1 and d.get("day") == day.isoformat() and [d["t0"], d["nh"]] == list(span(day)): return d
    except (OSError, EOFError, zlib.error, ValueError, KeyError, AttributeError): pass
    return {"v": 1, "day": day.isoformat(), "t0": span(day)[0], "nh": span(day)[1]}

def radar_whole(d):
    c = {g["name"]: g for g in d.get("cur") or []}
    return all(n in c and c[n]["got"] >= RADAR_MIN_HOURS * d["nh"] for n in (g[0] for g in RADAR))

def wants(d, today):
    """The parts still worth asking for."""
    day = dt.date.fromisoformat(d["day"]); age = (today - day).days; out = []
    if age < READY: return out
    for p in PARTS:
        if p in d and d[p] is None: continue
        if p == "cur":
            if age <= RADAR_KEEPS and not radar_whole(d) and not (age > SETTLE and d.get("curDone")): out.append(p)
        elif p not in d: out.append(p)
    return out

def settle(d, today, asked):
    """Name what is still to come; what can't come any more, or was asked for and absent after SETTLE days, is none."""
    day = dt.date.fromisoformat(d["day"]); age = (today - day).days
    for p in PARTS:
        if p in d: continue
        if p == "cur" and age > RADAR_KEEPS: d[p] = None
        elif p in asked and age > SETTLE: d[p] = None
    if "cur" in asked and age > SETTLE: d["curDone"] = True
    pend = [p for p in PARTS if p not in d or (p == "cur" and d[p] and not radar_whole(d) and age <= SETTLE)]
    d.pop("pend", None)
    if pend: d["pend"] = pend
    return d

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


holds = lambda d: ({p for p in PARTS if d.get(p)}, "pend" in d)      # what a day has, and whether more is to come

def stale(root, today):
    """What has had no new date for STALE days: a line each. The radar's server drops a day after about 91, so a quiet stop loses days for good."""
    try:
        with open(os.path.join(root, "index.json")) as f: last = json.load(f)["last"]
    except (OSError, ValueError, KeyError): last = {}
    old = (today - dt.timedelta(days=STALE)).isoformat()
    return [f"{p}: newest date on file is {last.get(p) or 'none'}" for p in PARTS if (last.get(p) or "") < old]


def update(root, today, cap=12):
    """One run. Returns the number of requests made."""
    cl = Client(cap); last = today - dt.timedelta(days=READY); every = [FIRST + dt.timedelta(days=i) for i in range((last - FIRST).days + 1)]
    want = {p: [] for p in PARTS}; held = {}
    for day in every:
        d = load(root, day); held[day] = holds(d)
        for p in wants(d, today): want[p].append(day)
    new = {p: [x for x in want[p] if (today - x).days <= SETTLE] for p in PARTS}
    old = {p: [x for x in want[p] if (today - x).days > SETTLE] for p in PARTS}
    todo = [(p, r) for p in PARTS for r in runs(new[p], RUN_DAYS[p])]                       # the newest dates first,
    todo += [("cur", r) for r in runs(old["cur"], RUN_DAYS["cur"])]                         # then the radar days about to expire, oldest first,
    todo += sorted(((p, r) for p in ("sst", "obs") for r in runs(old[p], RUN_DAYS[p])), key=lambda x: x[1][0], reverse=True)   # then back through the years
    for p, days in todo:
        if cl.dead or cl.left < (len(RADAR) if p == "cur" else 1): continue
        try: got = {"sst": get_sst, "obs": get_obs}[p](cl, days) if p != "cur" else [get_radar(cl, days, g) for g in RADAR]
        except Refused as e: print(f"{p} {days[0]} to {days[-1]}: {e}"); continue
        except Exception as e:  # noqa: BLE001   (an answer that isn't what was asked: nothing is kept, the next run asks again)
            print(f"::warning::past days, {p} {days[0]} to {days[-1]}: {type(e).__name__}: {e}"); continue
        for day in days:
            d = load(root, day)
            if p == "cur":
                have = {g["name"]: g for g in d.get("cur") or []}
                for m in got:
                    if day in m and m[day]["got"] >= have.get(m[day]["name"], {"got": 0})["got"]: have[m[day]["name"]] = m[day]
                if have: d["cur"] = [have[g[0]] for g in RADAR if g[0] in have]
            elif day in got: d[p] = got[day]
            settle(d, today, {p})
            if any(x in d for x in PARTS): save(root, d); held[day] = holds(d)
        print(f"{p} {days[0]} to {days[-1]}: {len(got) if p != 'cur' else [len(m) for m in got]} of {len(days)} days")
    have = [x for x in every if os.path.exists(path(root, x))]
    cur = [x for x in have if "cur" in held[x][0]]; newest = lambda p: max((x for x in have if p in held[x][0]), default=None)
    ix = {"v": 1, "built": dt.datetime.now(UTC).strftime("%Y-%m-%dT%H:%MZ"), "from": FIRST.isoformat(), "to": last.isoformat(), "curFrom": cur[0].isoformat() if cur else None,
          "have": [[r[0].isoformat(), r[-1].isoformat()] for r in runs(have, 10 ** 6)], "pend": [x.isoformat() for x in have if held[x][1]],
          "last": {p: newest(p) and newest(p).isoformat() for p in PARTS}}
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "index.json.tmp"), "w") as f: json.dump(ix, f, separators=(",", ":"))
    os.replace(os.path.join(root, "index.json.tmp"), os.path.join(root, "index.json"))
    print(f"past days: {len(have)} of {len(every)} dates on file, {len(cur)} with radar; {cl.n} requests")
    return cl.n


if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda k, v: a[a.index(k) + 1] if k in a else v
    if not a or a[0].startswith("-"): print(__doc__); sys.exit(2)
    day = dt.date.fromisoformat(opt("--today", dt.datetime.now(LA).date().isoformat())); update(a[0], day, int(opt("--max-requests", "12")))
    late = stale(a[0], day)
    for x in late: print(f"::error::Past days: no new date for over {STALE} days. {x}")
    sys.exit(3 if late else 0)
