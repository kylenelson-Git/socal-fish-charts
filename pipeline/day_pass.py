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
  - is under MAX_AGE_H old, and from a later day than the newest full-day map in app.json.
With none, or with the switch off, the file says {"pass": null}: the app then has no such choice, and an older copy saved on a phone
can't stand in for it. NASA failing keeps the pass in hand until it is too old. Nothing here can fail the build.

    SFC_BAJA_PASS=1 python3 day_pass.py --region baja     after baja.py, separate file daypass-baja.json
    SFC_DAY_PASS=1 python3 day_pass.py     after now.py; needs h5py, which it installs itself when there is a pass to read
"""
import base64, datetime as dt, hashlib, io, json, os, re, statistics, sys, tempfile, urllib.parse, urllib.request
from typing import NamedTuple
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
BAJA_PASS_CHECK = False  # Allow the explicitly marked, remote-checked case only.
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


class Area(NamedTuple):
    name: str
    bounds: tuple
    lat: np.ndarray
    lon: np.ndarray
    water: np.ndarray


MAIN = Area("main", (LON0, LAT0, LON1, LAT1), LAT, LON, WATER)


def baja_area():
    # The same cell centers as the main NOAA-20 pass. Round out to enclose
    # the entire Baja temperature grid. Use its own MUR coastline, not the
    # clear fraction of another day's map, to count water.
    lat = 31.95 - N.STEP * np.arange(504)
    lon = -118.81 + N.STEP * np.arange(497)
    water = np.ones((len(lat),len(lon)), dtype=bool)
    with open(os.path.join(os.path.dirname(__file__), "baja_land.json")) as f:
        rings = json.load(f)["rings"]
    if not rings:
        raise ValueError("no Baja land mask")
    for ring in rings:
        inside = np.zeros_like(water)
        for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1]):
            if y == v:
                continue
            rows = (lat>min(y,v)) & (lat<=max(y,v))
            inside[rows] ^= lon[None,:] < (x+(lat[rows,None]-y)*(u-x)/(v-y))
        water &= ~inside
    return Area("baja", (-118.8,21.9,-108.9,31.95), lat, lon, water)


def box_url(url, area):
    if area.name == "main":
        return N.box_url(url)
    i, k = (round((89.99-y)/N.STEP) for y in (area.lat[0],area.lat[-1]))
    j, l = (round((x+179.99)/N.STEP) for x in (area.lon[0],area.lon[-1]))
    box = f"[{i}:1:{k}][{j}:1:{l}]"
    ce = f"/time;/lat[{i}:1:{k}];/lon[{j}:1:{l}];/sea_surface_temperature[0:1:0]{box};/quality_level[0:1:0]{box}"
    return f"{url}.dap.nc4?dap4.ce=" + urllib.parse.quote(ce, safe="")


def catalog(now, http, clock, area=MAIN):
    """The passes over the chart in the last MAX_AGE_H hours: [{name, t, url, updated}], newest first."""
    q = urllib.parse.urlencode({"collection_concept_id": COLLECTION, "bounding_box": ",".join(map(str,area.bounds)),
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


def read_pass(path, t, area=MAIN):
    """A pass's box -> F, north row first, NaN where the satellite had no top-quality reading of the chart's water. Anything not as the
    contract says is an error, never a guess."""
    LAT, LON, WATER = area.lat, area.lon, area.water
    import h5py
    try:
        with h5py.File(path, "r") as f:
            la, lo, tm = (np.asarray(f[k][...], float).reshape(-1) for k in ("lat", "lon", "time"))
            s, q = f["sea_surface_temperature"], f["quality_level"]
            unit, scale, off, fill = str(N._one(s, "units", "")).lower(), N._one(s, "scale_factor"), N._one(s, "add_offset"), N._one(s, "_FillValue")
            tunit, raw, ql = str(N._one(f["time"], "units", "")), np.asarray(s[...]), np.asarray(q[...]).astype(int)
    except N.TimesUp: raise
    except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged or different file
        raise N.Damaged(f"unreadable file ({type(e).__name__})") from None
    if unit != "kelvin" or None in (scale, off, fill) or not np.issubdtype(raw.dtype, np.integer): raise N.NasaError(f"temperature isn't packed kelvin (units {unit!r})")
    n = len(LAT) * len(LON)
    if len(la) != len(LAT) or len(lo) != len(LON) or raw.size != n or ql.size != n: raise N.NasaError(f"wrong size {raw.shape}")
    if not (np.isfinite(la).all() and np.isfinite(lo).all()):
        raise N.NasaError("missing grid coordinates")
    if np.abs(la - LAT).max() > 0.002 or np.abs(lo - LON).max() > 0.002: raise N.NasaError("the grid isn't where it should be")
    if not tunit.startswith("seconds since 1981-01-01") or len(tm) != 1: raise N.NasaError(f"unexpected time ({tunit!r})")
    if abs((dt.datetime(1981, 1, 1, tzinfo=UTC) + dt.timedelta(seconds=tm[0]) - t).total_seconds()) > 20 * 60: raise N.NasaError("the file is for another time")
    raw, ql = raw.reshape(WATER.shape), ql.reshape(WATER.shape)
    if ql.max() > 5: raise N.NasaError(f"unknown quality level {ql.max()}")
    v = np.where((raw != fill) & (ql == 5) & WATER, F(raw * float(scale) + float(off) - 273.15), np.nan); seen = np.isfinite(v)
    odd = seen & ((v < F_MIN) | (v > F_MAX))
    if odd.sum() > ODD_SHARE * seen.sum(): raise N.NasaError(f"temperatures out of range ({np.nanmin(v):.0f} to {np.nanmax(v):.0f} F)")
    v[odd] = np.nan; return v


def share_of(v, area=MAIN):
    return float((np.isfinite(v) & area.water).sum() / area.water.sum())


def buoy_rows(folder, area=MAIN):
    """[(station, lat, lon, time, F)] on the chart's water, from the files fetch.py (8 days) and now.py (6 hours) downloaded."""
    west, south, east, north = area.bounds
    import pandas as pd
    out = []
    for name in ("m_buoy.csv", "now_buoy.csv"):
        try:
            d = pd.read_csv(os.path.join(folder, name), skiprows=[1], low_memory=False); d["f"] = F(pd.to_numeric(d.WTMP, errors="coerce")); d["t"] = pd.to_datetime(d.time, utc=True, errors="coerce")
            d = d.dropna(subset=["f", "t"]); d["station"] = d.station.astype(str).str.replace(r"\.0$", "", regex=True)
        except (OSError, ValueError, KeyError, AttributeError): continue
        for s, la, lo, t, f in zip(d.station, d.latitude, d.longitude, d.t, d.f):
            if not (s.isdigit() and south < la < north and west < lo < east and 40 < f < 90):
                continue
            if area.name == "main":
                sea = SEA[cell(la,lo)]
            else:
                sea = area.water[round((area.lat[0]-la)/N.STEP),round((lo-area.lon[0])/N.STEP)]
            if sea:
                out.append((s, float(la), float(lo), t.to_pydatetime(), float(f)))   # (the numbered moorings, as big_model.py)
    return out


def against_buoys(v, t, rows, area=MAIN):
    """{station: how far the pass was from it, F} for the buoys read within BUOY_MIN minutes of the pass where it saw the water."""
    LAT, LON = area.lat, area.lon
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


def collect(folder, st, now, env, http, budget, area=MAIN):
    """Asks NASA for the passes not seen yet; what each one was goes into `st`, the usable ones into <name>.npz. Raises what stopped it."""
    user, pw, tok = env.get("EARTHDATA_USERNAME", ""), env.get("EARTHDATA_PASSWORD", ""), ""
    try:
        with N.wall(budget):
            if not (user and pw): raise N.NasaError("no Earthdata login set")
            http, clock = http or pace.default_http(), pace.Clock(budget)
            def wanted(e):
                x = st.get(e["name"])
                return x is None or x["updated"] != e["updated"] or 0 < x.get("tries", 0) < MAX_TRIES or (x.get("kept") and not os.path.exists(os.path.join(folder, e["name"] + ".npz")))
            entries = catalog(now, http, clock, area)
            revisions = {e["name"]: e["updated"] for e in entries}
            if len(revisions) != len(entries) or len(entries) >= 30:
                revisions = {}  # duplicate or possibly incomplete catalog
            todo = [e for e in entries if wanted(e)][:MAX_NEW]
            if not todo: return revisions
            N.ensure_h5py(clock); tok = pace.get_token(user, pw, http, clock)
            gone = 0
            with tempfile.TemporaryDirectory() as tmp:
                for e in todo:
                    p, x = os.path.join(tmp, "p.nc4"), {"updated": e["updated"]}; keep = os.path.join(folder, e["name"] + ".npz"); old = st.get(e["name"], {})
                    try:
                        try: pace.download(box_url(e["url"], area), p, tok, http, clock, N.MAX_BYTES)
                        except IncompleteRead: raise N.Damaged("cut off before its end") from None
                        except pace.PaceError as err:   # 401 and 403: our login. 408 and 429: slow down. Any other 4xx is about this one file
                            if re.match(r"NASA answered HTTP 4(?!01|03|08|29)", str(err)): raise N.Damaged(f"listed, but {err}") from None
                            raise
                        v = read_pass(p, e["t"], area); x["share"] = round(share_of(v, area), 4)
                        if share_of(v, area) >= SCRAP:
                            np.savez_compressed(keep, f=np.round(v, 2).astype("f4"))
                            x["kept"] = True
                            if BAJA_PASS_CHECK:
                                with open(keep, "rb") as f:
                                    x["revisionHash"] = hashlib.sha256(f.read()).hexdigest()
                        print(f"daypass: {stamp(e['t'])} saw {100 * x['share']:.0f}% of the water")
                    except N.Damaged as err: x["tries"] = (old.get("tries", 0) if old.get("updated") == e["updated"] else 0) + 1; x["why"] = str(err); x.update({k: old[k] for k in ("kept", "share", "off", "offRevision") if old.get("kept") and os.path.exists(keep) and k in old}); print(f"daypass: {stamp(e['t'])} {err}")   # (a good copy in hand stands)
                    except pace.PaceError as err:   # a server error on this one: the others may do, and it is asked for again next build
                        gone += 1
                        if not str(err).startswith("NASA answered HTTP 5") or gone >= MAX_GONE: raise
                        print(f"daypass: {stamp(e['t'])} {err}"); continue
                    except N.TimesUp: raise
                    except N.NasaError as err: x["why"] = str(err); print(f"daypass: {stamp(e['t'])} refused: {err}")   # for what is in it: asked for again only when NASA posts it again
                    if not x.get("kept") and os.path.exists(keep): os.remove(keep)
                    st[e["name"]] = x
            return revisions
    except Exception as e:  # noqa: BLE001
        raise N.NasaError(N.why(e, user, pw, tok)) from None


def full_day(data, area=MAIN):
    '''The newest full-day map's day in app.json, or "".'''
    if area.name == "baja":
        with open(os.path.join(data,"baja.json")) as f:
            day = json.load(f)["t"]["day"]
        return dt.date.fromisoformat(day).isoformat()
    try: return str(json.load(open(os.path.join(data, "app.json")))["sdays"][-1])[:10]
    except (OSError, ValueError, KeyError, IndexError, TypeError): return ""


def crossings(names):
    """The files, newest first, as crossings: [[name, ...], ...]. Files that follow each other within JOIN_MIN are one."""
    out = []
    for name in sorted(names, reverse=True):
        if out and pass_time(out[-1][-1]) - pass_time(name) <= dt.timedelta(minutes=JOIN_MIN): out[-1].append(name)
        else: out.append([name])
    return out


def station_inventory():
    # Read the existing local store only. Never refresh the station list here.
    import ndbc_all
    return ndbc_all.load().get("passList")


def no_local_buoys(folder, now, area):
    """Empty readings alone cannot establish that an area has no buoys."""
    try:
        import pandas as pd
        from ndbc_all import LIST_MAX_S, H, REACH_H
        inventory = station_inventory()
        west, south, east, north = area.bounds
        left, right, bottom, top = inventory["box"]
        stations = inventory["list"]
        if not (left <= west and bottom <= south and right >= east and top >= north
                and stations["st"] and 0 <= now.timestamp() - stations["at"] <= LIST_MAX_S):
            return False
        present = {row[0] for row in stations["st"] if row}
        for sid, known in inventory.get("water", {}).items():
            if known is True and sid not in present:
                lat, lon = inventory["positions"][sid]
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    return False
                if west <= lon <= east and south <= lat <= north:
                    return False
        for station, _, lat, lon in stations["st"]:
            if not station or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return False
            if west <= lon <= east and south <= lat <= north:
                reports = inventory.get("water", {}).get(station)
                top = int(now.timestamp() // H)
                if not isinstance(reports, list) or not set(range(top-REACH_H, top)).issubset(reports):
                    return False
        for name in ("m_buoy.csv", "now_buoy.csv"):
            d = pd.read_csv(os.path.join(folder, name), skiprows=[1], low_memory=False)
            times = pd.to_datetime(d.time, utc=True, errors="raise")
            if (d.empty or d[["station", "latitude", "longitude", "time"]].isna().any().any()
                    or not d.latitude.between(-90, 90).all() or not d.longitude.between(-180, 180).all()):
                return False
            valid = pd.to_numeric(d.WTMP, errors="raise").between(4.45, 32.22)
            if (valid & d.longitude.between(west, east) & d.latitude.between(south, north)).any():
                return False
            if not valid.any() or not dt.timedelta(0) <= now - times[valid].max() <= dt.timedelta(hours=6):
                return False
        return True
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return False


def crossing_ids(names, st, catalog):
    """Use provider revisions, not the local grid hashes (the areas differ)."""
    if not catalog or not names:
        return None
    group = next((g for g in crossings(catalog) if names[0] in g), None)
    if group != names or any(not catalog[k] or st[k].get("updated") != catalog[k]
                             or st[k].get("why") or st[k].get("tries") for k in names):
        return None
    return {k: catalog[k] for k in names}


def main_decisions(path, now):
    try:
        with open(path) as f:
            proof = json.load(f)
        with open(os.path.join(DATA, "daypass.json")) as f:
            main = json.load(f)
        when = dt.datetime.fromisoformat(proof["built"])
        if (proof["sat"] == SAT and main["built"] == stamp(when)
                and dt.timedelta(0) <= now - when <= dt.timedelta(minutes=BUOY_MIN)
                and isinstance(proof["approved"], list)):
            return proof["approved"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return []


def log_baja_difference(v, area, when):
    """Diagnostics only. Compare clear cells to the nearest daily cell, south of the border adjustment."""
    try:
        with open(os.path.join(DATA, "baja.json")) as f:
            daily = json.load(f)["t"]
        day = dt.date.fromisoformat(daily["day"])
        if not 0 <= (when.astimezone(PT).date() - day).days <= 1:
            return
        if not daily["temp"].startswith("t15:") or not daily["res"] > 0:
            return
        data = np.frombuffer(base64.b64decode(daily["temp"][4:], validate=True), "u1").reshape(daily["ny"], daily["nx"])
        y = np.rint((area.lat - daily["lat0"]) / daily["res"]).astype(int)
        x = np.rint((area.lon - daily["lon0"]) / daily["res"]).astype(int)
        iy = np.where((area.lat < LAT0 - 1.5) & (y >= 0) & (y < data.shape[0]))[0]
        ix = np.where((x >= 0) & (x < data.shape[1]))[0]
        cells = data[np.ix_(y[iy], x[ix])]
        mask = area.water[np.ix_(iy, ix)] & (cells != 255)
        diff = (v[np.ix_(iy, ix)] - (50 + .15 * cells))[mask]
        diff = diff[np.isfinite(diff)]
        if diff.size:
            q1, mid, q3 = np.percentile(diff, [25, 50, 75])
            print(f"daypass: Baja {stamp(when)} minus daily {day}, {diff.size} cells, median {mid:+.2f} F, IQR {q3-q1:.2f} F")
    except Exception:  # A bad comparison file never changes the pass decision.
        print("daypass: Baja comparison unavailable")


def choose(folder, st, now, rows, last_full, area=MAIN, archive=None, review=None):
    candidates = checked_crossings(folder, st, now, rows, last_full if archive is None else "", area, review)
    if archive is None:
        if review is not None:
            # Visit older crossings too, even after choosing the newest.
            chosen = next(candidates, None)
            for _ in candidates:
                pass
            return chosen
        return next(candidates, None)
    archive.extend(candidates)
    return next((p for p in archive if p["day"] > last_full), None)


def checked_crossings(folder, st, now, rows, last_full, area=MAIN, review=None):
    """Verified passes, newest first. A pass checked against the buoys once stays checked."""
    LAT, LON, WATER = area.lat, area.lon, area.water
    for names in crossings(k for k, x in st.items() if x.get("kept")):
        parts = {}
        ids = crossing_ids(names, st, review["catalog"]) if review else None
        guarded = review is not None and area.name == "baja"
        if guarded:
            review["held"].update(stamp(pass_time(k)) for k in names)
            if not ids or ids not in review["approved"]:
                continue
        for name in names:
            kept = os.path.join(folder, name + ".npz")
            try:
                # The grid may have been replaced just before a build stopped,
                # leaving the previous status.json. Check the same bytes we read.
                with open(kept, "rb") as f:
                    raw = f.read()
                revision = hashlib.sha256(raw).hexdigest()
                with np.load(io.BytesIO(raw)) as z: v = z["f"].astype(float)
                if v.shape != WATER.shape: raise ValueError("size")
                item = st[name]
                if ids and item.get("revisionHash") != revision:
                    # A replaced grid must not inherit the previous source ID.
                    ids = None
                prior = item.get("off", {}) if item.get("offRevision") == revision else {}
                off = {**prior, **against_buoys(v, pass_time(name), rows, area)}
                item.update(off=off, offRevision=revision)
                if off and abs(statistics.median(off.values())) > MAX_OFF_F: print(f"daypass: {stamp(pass_time(name))} left out: {statistics.median(off.values()):+.1f} F from the {len(off)} buoys"); continue   # each half by its own buoys, so a good one can't hide a bad one
                parts[name] = v
            except Exception as e:  # noqa: BLE001 - a damaged copy: fetched again next build
                print(f"daypass: the kept copy of {stamp(pass_time(name))} can't be read ({type(e).__name__})")
                if os.path.exists(kept): os.remove(kept)
        if not parts or (guarded and (not ids or len(parts) != len(names))): continue
        main = max(parts, key=lambda k: share_of(parts[k],area)); v, t = parts[main], pass_time(main)   # its time: the part that saw the most
        for name in parts: v = np.where(np.isnan(v), parts[name], v)
        day = t.astimezone(PT).date().isoformat()
        if share_of(v, area) < MIN_SHARE or now - t >= dt.timedelta(hours=MAX_AGE_H): continue
        if day <= last_full:
            if guarded:
                review["held"].discard(stamp(t))
            continue
        off = {k: d for name in parts for k, d in st[name]["off"].items()} | st[main]["off"]
        if guarded and not off and review["absent"]:
            checks = {"n": 0, "mid": None, "check": "main-only"}
        else:
            if len(off) < MIN_BUOYS:
                print(f"daypass: {stamp(t)} waits: only {len(off)} buoys to check it with")
                continue
            mid = round(statistics.median(off.values()), 2)
            if abs(mid) > MAX_OFF_F: continue
            checks = {"n": len(off), "mid": mid}
        if guarded:
            review["held"].discard(stamp(t))
            review.setdefault("verified", {})[stamp(t)] = ids
            log_baja_difference(v, area, t)
        elif ids and len(parts) == len(names):
            review["approved"].append(ids)
        q = np.where(np.isnan(v), 255, np.clip(np.rint((v - 45) / 0.16), 0, 254)).astype("u1")[::-1]   # big_export.py's T16, south row first
        yield {"sat": SAT, "t": stamp(t), "day": day, "seen": round(100 * share_of(v, area)), "buoys": checks, "credit": CREDIT,
                "grid": {"lat0": round(float(LAT[-1]), 4), "lon0": round(float(LON[0]), 4), "res": N.STEP, "nx": len(LON), "ny": len(LAT)}, "t16": "t16:" + base64.b64encode(q.tobytes()).decode()}
    return None


def pass_digest(result):
    return hashlib.sha256(json.dumps(result, sort_keys=True, allow_nan=False).encode()).hexdigest()


def matched_baja(data):
    """Only the exact grid checked in this build can borrow the northern decision."""
    if not BAJA_PASS_CHECK:
        return False
    try:
        with open(os.path.join(HERE, "in", "daypass-baja", "verified.json")) as f:
            verified = json.load(f)
        when = dt.datetime.fromisoformat(verified["built"])
        ids = verified["ids"]
        return (data["built"] == stamp(when) and data["pass"]["sat"] == SAT
                and verified["digest"] == pass_digest(data["pass"])
                and isinstance(ids, dict) and bool(ids)
                and data["pass"]["t"] in [stamp(pass_time(k)) for k in ids]
                and ids in main_decisions(os.path.join(HERE, "in", "daypass", "checked.json"), when))
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return False


def publish_pass(base, now, result, held=None):
    """Replace the public pass only after a complete, readable sibling is ready."""
    os.makedirs(DATA, exist_ok=True)
    data = {"v": 1, "built": stamp(now), "pass": result}
    if base == "daypass-baja":
        data["region"] = "baja"
        if held:
            data["held"] = sorted(held)
    pending = tempfile.NamedTemporaryFile(mode="w", dir=DATA, prefix="."+base+"-", suffix=".tmp", delete=False)
    try:
        with pending as f:
            json.dump(data, f, separators=(",", ":"))
        os.chmod(pending.name, 0o644)
        os.replace(pending.name, os.path.join(DATA, base+".json"))
    finally:
        try:
            os.unlink(pending.name)
        except FileNotFoundError:
            pass


def run(now=None, env=None, http=None, budget=BUDGET_S, region="main"):
    """One region per run. A failed feed produces a null pass for that region."""
    env = os.environ if env is None else env; now = now or dt.datetime.now(UTC); got = None
    if region not in ("main","baja"):
        raise ValueError("unknown pass region")
    baja = region == "baja"
    base = "daypass-baja" if baja else "daypass"
    switch = "SFC_BAJA_PASS" if baja else SWITCH
    proof = os.path.join(HERE, "in", "daypass", "checked.json")
    review = None
    if BAJA_PASS_CHECK and not baja:
        try:
            os.remove(proof)
        except FileNotFoundError:
            pass
        except OSError:
            print("daypass: could not invalidate the local decision")
    if baja:
        # Invalidate a carried result before any slow work. A retry can
        # still use the independently checked grids in in/daypass-baja.
        publish_pass(base, now, None)
    try:
        if env.get(switch, "0") != "1": print(f"daypass: off ({switch} is not 1)")
        else:
            area = baja_area() if baja else MAIN
            folder = os.path.join(HERE, "in", base); os.makedirs(folder, exist_ok=True); st = load(folder)
            catalog_ids = {}
            try: catalog_ids = collect(folder, st, now, env, http, budget, area)
            except N.NasaError as e: print(f"::warning::Same-day pass: NASA wasn't any help ({e}); a pass in hand stands until it is {MAX_AGE_H} hours old")
            for k in [k for k in st if not now - dt.timedelta(hours=MAX_AGE_H, minutes=JOIN_MIN) < pass_time(k) <= now]: del st[k]   # (a crossing's first half stays as long as its second)
            for f in os.listdir(folder):
                if f.endswith(".npz") and not st.get(f[:-4], {}).get("kept"): os.remove(os.path.join(folder, f))
            archive = [] if not baja and env.get("SFC_PASS_ROW") == "1" else None
            if BAJA_PASS_CHECK:
                review = dict(catalog=catalog_ids, approved=[], held=set())
                if baja:
                    review["held"].update(stamp(pass_time(k)) for k in (catalog_ids or {}))
                    review["approved"] = main_decisions(proof, now)
                    review["absent"] = no_local_buoys(os.path.join(HERE, "in"), now, area)
            rows = buoy_rows(os.path.join(HERE, "in"), area) if any(x.get("kept") for x in st.values()) else []
            got = choose(folder, st, now, rows, full_day(DATA, area), area, archive=archive, review=review)
            if archive is not None:
                # Local handoff only. The small public same-day file stays unchanged.
                with open(os.path.join(folder, "row.json"), "w") as f:
                    json.dump({"v": 1, "built": stamp(now), "passes": archive}, f, separators=(",", ":"))
            with open(os.path.join(folder, "status.json"), "w") as f:
                json.dump(st, f, indent=1)
            if review and not baja:
                try:
                    with open(proof + ".tmp", "w") as f:
                        json.dump(dict(built=now.isoformat(), sat=SAT, approved=review["approved"]), f)
                    os.replace(proof + ".tmp", proof)
                except OSError:
                    print("daypass: no decision available for Baja")
            if got and got["buoys"].get("check") == "main-only":
                # Private to this build. Never copy file IDs to the public chart.
                target = os.path.join(folder, "verified.json")
                with open(target + ".tmp", "w") as f:
                    json.dump(dict(built=now.isoformat(), ids=review["verified"][got["t"]],
                                   digest=pass_digest(got)), f)
                os.replace(target + ".tmp", target)
                print(f"daypass: {got['t']}, no local buoys, checked on main")
            else:
                print(f"daypass: {got['t']}, {got['seen']}% of the water, {got['buoys']['mid']:+.1f} F from {got['buoys']['n']} buoys" if got else "daypass: no pass to show this build")
    except Exception as e:  # noqa: BLE001 - one extra choice on the map never costs the build
        got = None; print(f"::warning::Same-day pass: left out this build ({type(e).__name__})")
    if baja and review:
        publish_pass(base, now, got, review["held"])
    elif not baja or got is not None:
        publish_pass(base, now, got)
    return 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", choices=("main","baja"), default="main")
    sys.exit(run(region=parser.parse_args().region))
