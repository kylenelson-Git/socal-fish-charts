"""Every buoy at once (Dec 24, 2026): NDBC keeps one file for each of the last 24 hours with every station's readings of that hour
(data/hourly2/hour_HH.txt, redone about every 20 minutes) and one with every station's newest reading (data/latest_obs/latest_obs.txt,
about every 5). A run reads the newest reading and the last two hours, 3 files, where ndbc.py's station files took 43. Compared on
Dec 24, 2026: the same 980 rows for our 38 reporting stations in 6 hours, the same values, never older, often one report newer.

What was read is kept between runs (buoys/store.json.gz, daily.yml's cache): 9 days for every station, 46 for the four the current forecast fits its wind
to. An hour is read again every run while it is one of the last two, hourly until 3 hours after its end (reports come in late), and once
more 12 hours after it. The station files are read only when
the store has a hole or doesn't reach back far enough: a new or lost cache, or an hour never read well before its file was overwritten.

In the store, `from` is the hour since which every hour is there (`wfrom` for the four wind stations), `sure` the last hour checked for
that on leaving the files' reach, `hours` when each hour was last read, `gaps` the stations whose own file failed in the last full read.

ndbc.table() uses this when the buoy center is the only source (SFC_NDBC_ONLY=1). Any failure raises, and it reads the station files instead."""
import gzip, json, os, time
import polite; polite.install()   # NOAA requests: our user agent with the contact, and counted (polite.py)

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(os.environ.get("SFC_BUOY_DIR") or os.path.join(HERE, "buoys"), "store.json.gz")
BASE = "https://www.ndbc.noaa.gov/data/"
BOX = (-120.7, -115.7, 30.2, 34.6)          # now.py's box, the larger one
PASS_BOX = (BOX[0], -108.9, 21.9, BOX[3])  # station inventory only, never the readings box
WIND = ("46086", "46025", "46047", "46069") # forecast_currents.py's STATIONS
COLS = ("WDIR", "WSPD", "GST", "WVHT", "DPD", "MWD", "ATMP", "WTMP")
KEEP_D, KEEP_WIND_D = 9, 46
LATE_S = 3 * 3600     # reports come in for about this long after their hour
REACH_H = 22          # hour_HH.txt is overwritten a day later: hours older than this can't be read any more
FILE_S = 30           # one file (about half a megabyte)
AGAIN_NEW_S, AGAIN_OLD_S = 600, 3300   # the last two hours aren't read twice within 10 minutes (fetch.py and now.py in one build), older ones within the hour
LIST_S, LIST_MAX_S = 86400, 30 * 86400 # the station list is read once a day; if it can't be, the old one serves this long
FROZEN_MIN = 150      # nothing in the whole box newer than this: NDBC's files have stopped, whatever they answer
H = 3600


empty = lambda: {"v": 1, "box": list(BOX), "list": None, "from": None, "wfrom": None, "sure": None, "hours": {}, "rows": {}, "gaps": [], "latest": 0}


def load():
    try:
        with gzip.open(STORE, "rt") as f: s = json.load(f)
        if s["v"] == 1 and s["box"] == list(BOX): s = {**empty(), **s}; s["rows"] = {k: {int(t): v for t, v in r.items()} for k, r in s["rows"].items()}; s["hours"] = {int(h): t for h, t in s["hours"].items()}; return s
    except Exception:  # noqa: BLE001  (none yet, or damaged: start again)
        pass
    return empty()


def save(s, now):
    for k, r in s["rows"].items():
        cut = (now - (KEEP_WIND_D if k in WIND else KEEP_D) * 86400) // 60
        s["rows"][k] = {t: v for t, v in r.items() if t >= cut}
    s["hours"] = {h: t for h, t in s["hours"].items() if h * H > now - 30 * H}
    try:
        os.makedirs(os.path.dirname(STORE), exist_ok=True)
        with gzip.open(STORE + ".part", "wt", compresslevel=5) as f: json.dump(s, f, separators=(",", ":"))
        os.replace(STORE + ".part", STORE)
    except OSError as e: print(f"NDBC: the store wasn't saved ({e})")   # the next run reads more, that's all


def parse(text, ids, latest=False, hour=None):
    """{station: {minute since 1970: [values]}} of one file. The columns go by the header's names, the date by its place.
    With `hour` (since 1970): only its rows, and the share of the file's rows, everyone's, that are of that hour."""
    import calendar
    L = text.splitlines(); hdr = L[0].lstrip("#").split() if L else []; d = 3 if latest else 1
    if len(L) < 3 or hdr[0] != "STN" or hdr[d + 1:d + 5] != ["MM", "DD", "hh", "mm"] or any(c not in hdr[d + 5:] for c in COLS): raise RuntimeError("not the file it should be")
    at = [hdr.index(c, d + 5) for c in COLS]; out, day, of, n = {}, time.strftime("%Y %m %d %H", time.gmtime((hour or 0) * H)).split(), 0, 0
    for ln in L[2:]:
        p = ln.split(); sid = p[0].upper() if p else ""
        if len(p) != len(hdr): continue
        if hour is not None:
            n += 1
            if p[d:d + 4] != day: continue
            of += 1
        if sid not in ids: continue
        try: t = calendar.timegm((*(int(x) for x in p[d:d + 5]), 0)) // 60
        except ValueError: continue
        out.setdefault(sid, {})[t] = [None if p[i] == "MM" else p[i] for i in at]
    return out if hour is None else (out, of / max(n, 1))


def put(s, got, now, fill=False):
    """fill (the newest-reading file, whose rows sometimes lack a value): only what the store doesn't have."""
    for sid, r in got.items():
        mine = s["rows"].setdefault(sid, {})
        for t, v in r.items():
            if t * 60 > now + H: continue   # a buoy with a wrong clock
            mine[t] = [b if a is None else a for a, b in zip(mine[t], v)] if fill and t in mine else v


def own(s, sid, rows):
    """A station's own file into the store."""
    if rows: s["rows"].setdefault(sid, {}).update({int(t.timestamp()) // 60: [r.get({"WDIR": "WD"}.get(c, c)) for c in COLS] for t, r in rows})


def stations(s, now, end):
    """[[id, name, lat, lon]] in BOX, read once a day."""
    import ndbc
    old = s["list"]
    if old and 0 <= now - old["at"] < LIST_S: return old["st"]
    end = min(end, time.monotonic() + 2 * FILE_S)
    try:
        wide = [list(x) for x in ndbc.by(end, lambda: ndbc.stations(*PASS_BOX, FILE_S, end))]
        st = [x for x in wide if BOX[2] <= x[2] <= BOX[3] and BOX[0] <= x[3] <= BOX[1]]
    except Exception as e:  # noqa: BLE001
        if not old or now - old["at"] > LIST_MAX_S: raise
        print(f"NDBC: the station list failed ({e}); using the one from {(now - old['at']) / H:.0f} h ago"); return old["st"]
    if not st: raise RuntimeError("the station list is empty")
    if old and {x[0] for x in st} - {x[0] for x in old["st"]}: s["from"] = None   # a new station: its history comes with the station files
    # Active stations lists positions, not instruments. Keep evidence of
    # water reports by ID permanently, even after readings expire or the
    # station temporarily disappears. On first sight an outage lasting the
    # entire hourly window can look like a station without a thermometer.
    # Baja still requires the main chart's check of the same crossing.
    previous = s.get("passList", {})
    prior = previous.get("water", {})
    # A station missing from a fresh list has not moved out of range.
    positions = dict(previous.get("positions", {}))
    for k, _, lat, lon in previous.get("list", {}).get("st", []) + wide:
        if prior.get(k) is True:
            positions[k] = [lat, lon]
    listed = {x[0] for x in wide}
    s["passList"] = {"box": list(PASS_BOX), "list": {"at": now, "st": wide},
                     "positions": positions,
                     "water": {k: v for k, v in prior.items() if v is True or k in listed}}
    observe_water(s, s["rows"], now)
    s["list"] = {"at": now, "st": st}; save(s, now); return st   # (saved at once: ndbc.table() uses it if the rest fails)


def observe_water(s, reports, now):
    """Keep capabilities only. One missing WTMP does not prove a wind-only station."""
    if "passList" not in s: return
    water = s["passList"]["water"]
    for sid, rows in reports.items():
        if water.get(sid) is True: continue
        hours = set(water.get(sid, []))
        for minute, values in rows.items():
            if minute * 60 > now + H: continue
            if values[COLS.index("WTMP")] is not None:
                water[sid] = True
                break
            if not any(v is not None for v in values): continue
            hours.add(minute // 60)
        else:
            # Retain hour numbers only. Require every completed hour in the
            # existing hourly window before treating a station as non-water.
            water[sid] = sorted(h for h in hours if h >= now // H - REACH_H)


def due(s, now, days):
    """The hours (since 1970) to read this run, newest first."""
    top = int(now // H); reach = range(top, top - REACH_H, -1); out = []
    for h in reach:
        read, end = s["hours"].get(h), (h + 1) * H
        if h == top and now % H < 480: continue   # the file still holds yesterday's hour
        if read is None: ok = s["from"] is None and h * H > now - days * 86400 - H or s["from"] is not None and h >= s["from"]
        elif h >= top - 1: ok = now - read >= AGAIN_NEW_S
        elif read < end + LATE_S: ok = now - read >= AGAIN_OLD_S
        else: ok = read < end + 12 * H <= now
        if ok: out.append(h)
    return out


def read(days, deadline, now=None):
    """(stations, store) with every reading of the last `days` days, or an error."""
    import ndbc
    now = time.time() if now is None else now; s = load(); st = stations(s, now, deadline); ids = {x[0] for x in st}; top = int(now // H)
    if s["sure"] is None: s.update(**{"from": None, "wfrom": None})
    if s["from"] is not None:   # an hour that left the files' reach without a good read is a hole: the station files again
        for h in range(max(s["sure"], s["from"] - 1) + 1, top - REACH_H + 1):
            if s["hours"].get(h, 0) < (h + 1) * H + LATE_S:
                print(f"NDBC: {time.strftime('%b %d %H', time.gmtime(h * H))}Z was never read well, so the history has a hole"); s.update(**{"from": None, "wfrom": None}); break
        s["sure"] = max(s["sure"], top - REACH_H)
    back, full = now - days * 86400, False
    if days > 1 and (s["from"] is None or s["from"] * H > back + H):   # the history isn't there: every station's own file, once
        print("NDBC: no history in the store; reading the station files")
        series = ndbc.series(st, 45, deadline)   # (raises when too many fail)
        full = True; s["gaps"] = [x[0] for x, r in zip(st, series) if isinstance(r, ndbc.Gap)]
        for x, rows in zip(st, series): own(s, x[0], rows)
        s["from"], s["wfrom"], s["sure"] = top - KEEP_D * 24, top - 45 * 24, top - REACH_H
        for h in range(top - 3, top - REACH_H, -1): s["hours"][h] = now   # the station files have them (the last three hours are read below as well: they may be ahead)
    elif days > 1 and s["gaps"]:   # only the stations that failed then
        again = [x for x in st if x[0] in s["gaps"]]
        for x, rows in zip(again, ndbc._within(again, 45, min(deadline, time.monotonic() + 2 * FILE_S))):
            if isinstance(rows, ndbc.Gap): print(f"NDBC: {x[0]}'s own file failed again ({rows.why})")
            else: own(s, x[0], rows); s["gaps"].remove(x[0])
    wide_ids = ids | {x[0] for x in s.get("passList", {}).get("list", {}).get("st", [])}
    need = due(s, now, days); must = set() if full else {h for h in need if h >= top - 1 or s["from"] is None}
    def get(p): return ndbc.by(deadline, lambda: ndbc._get_again(BASE + p, max(1.0, min(FILE_S, deadline - time.monotonic())), deadline))
    n = 0
    for h in need:
        try:
            reports, share = parse(get(f"hourly2/hour_{h % 24:02d}.txt"), wide_ids, hour=h)
            got = {k: v for k, v in reports.items() if k in ids}
            had = sum(any(t // 60 == h for t in r) for r in s["rows"].values())
            # yesterday's hour still (each is redone from about 8 minutes past), or a file cut short: not read, whatever it answers
            if (h < top or now % H > 2100) and share < (.95 if h < top - 1 else .2 if h < top else 1e-9): raise RuntimeError("it still holds yesterday's hour: NDBC's files have stopped")
            if h < top - 1 and len(got) < .8 * had: raise RuntimeError(f"only {len(got)} of {had} stations in it")
        except Exception as e:  # noqa: BLE001
            if h in must: raise RuntimeError(f"hour {h % 24:02d}: {e}") from None
            print(f"NDBC: hour {h % 24:02d}'s file failed ({e}); asked again next run")
            if time.monotonic() >= deadline: break
            continue
        for k, r in s["rows"].items():   # what NDBC has withdrawn goes: a row the file skips, in a settled hour the last one too. (A station it lacks altogether keeps its rows: the file may be cut short. NDBC mostly blanks a bad value and leaves the row, and that comes through)
            for t in [t for t in r if t // 60 == h and got.get(k) and t not in got[k] and (h < top - 1 or t < max(got[k]))]: del r[t]
        observe_water(s, reports, now)
        put(s, got, now); s["hours"][h] = now; n += 1
    if s["from"] is None and need: s["from"], s["sure"] = min(need), min(need) - 1
    if now - s["latest"] >= AGAIN_NEW_S:
        try:
            reports = parse(get("latest_obs/latest_obs.txt"), wide_ids, latest=True)
            observe_water(s, reports, now)
            put(s, {k: v for k, v in reports.items() if k in ids}, now, fill=True); s["latest"] = now; n += 1
        except Exception as e: print(f"NDBC: the newest-reading file failed ({e}); going by the hours")  # noqa: BLE001
    new = max((t for k in ids for t in s["rows"].get(k, ())), default=0)
    if now / 60 - new > FROZEN_MIN and not full: raise RuntimeError(f"nothing newer than {(now / 60 - new) / 60:.1f} hours in the whole box")
    save(s, now); print(f"NDBC: {n} files with every buoy read ({len(need)} hours due)")
    return st, s


def table_rows(lon0, lon1, lat0, lat1, days, deadline):
    """What ndbc.table() writes: [(id, name, lat, lon)] in the box and each one's [(time, {column: value})]."""
    import datetime as dt
    if not (BOX[0] <= lon0 and lon1 <= BOX[1] and BOX[2] <= lat0 and lat1 <= BOX[3]): raise RuntimeError("the box is larger than the store's")
    now = time.time(); st, s = read(days, deadline, now); cut = (now - days * 86400) / 60
    st = [tuple(x) for x in st if lat0 <= x[2] <= lat1 and lon0 <= x[3] <= lon1]
    when = lambda t: dt.datetime.fromtimestamp(t * 60, dt.timezone.utc)
    return st, [[(when(t), dict(zip(("WD",) + COLS[1:], v))) for t, v in s["rows"].get(x[0], {}).items() if t >= cut] for x in st]


def wind_rows(sid, days=40):
    """[(seconds, speed m/s, direction from)] the store holds for one of WIND, or None when it doesn't reach back `days` or is over 3 hours old."""
    s = load(); now = time.time()
    if s["wfrom"] is None or sid in s["gaps"] or s["wfrom"] * H > now - days * 86400 or not s["hours"] or now - max(s["hours"].values()) > 3 * H: return None
    return [(t * 60, float(v[1]), float(v[0])) for t, v in sorted(s["rows"].get(sid, {}).items()) if v[0] is not None and v[1] is not None]
