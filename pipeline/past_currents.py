"""The last few days of measured surface current for the map's Currents button (web/data/pastcur.json).

Made from the hourly radar record forecast_currents.py already keeps between runs (pipeline/in/hfr_*.npz), so it asks NOAA for
nothing. Every third hour gets a map: the average of that hour and the ones on either side, with the same quality checks as "now"
(currents.py clean()) and the same rule that a cell needs two readings of the three. A cell or an hour the radar didn't cover stays
blank: nothing is filled in, and nothing here is a forecast.

  {"v": 1, "built", "step": 3, "newest": epoch hour, "src",
   "grids": [{"name", "lat0", "lon0", "dlat", "dlon", "nx", "ny", "h": [epoch hours], "u": ["i8:..."], "v": ["i8:..."]}]}

First it puts newer radar on the Now map when this run's own read of it failed (freshen(), plans/radar-late-reading.md).

Kept to DAYS Pacific days back, so a phone can line the currents up with a satellite map that is a few days old.
"""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd
import check, currents, forecast_currents as fc, polite

HERE = os.path.dirname(os.path.abspath(__file__))
IN, OUT = fc.IN, os.path.join(HERE, "..", "web", "data", "pastcur.json")
DAYS, STEP, H = 5, 3, 3600
MAX_AGE_H = 18          # the forecast's own limit for the radar's newest hour
MIN_SHARE = 0.25        # an hour counts with a quarter of the best hour's coverage or more (currents.py's rule for a covered hour)
MAX_NOW_H = 10          # freshen(): check.py refuses a fresh grid over 12 hours old, by the minute and some minutes later in the build
PT = ZoneInfo("America/Los_Angeles")


def first_hour(now_h):
    """The epoch hour Pacific midnight fell on, DAYS days before today."""
    d = dt.datetime.fromtimestamp(now_h * H, PT).date() - dt.timedelta(days=DAYS)
    return int(dt.datetime(d.year, d.month, d.day, tzinfo=PT).timestamp() // H)


def maps(name, h0, lat, lon, U, V, now_h):
    """One grid's maps, or None when the record has nothing recent. U, V: [hour, y, x] in cm/s with NaN, starting at epoch hour h0."""
    a = max(h0, first_hour(now_h) - 1); U, V = U[a - h0:], V[a - h0:]
    U, V, good, _, _ = currents.clean(U / 100, V / 100); n = good.reshape(len(good), -1).sum(1)
    if not n.max(initial=0): return None
    covered = n > MIN_SHARE * n.max(); newest = a + int(np.where(covered)[0].max())
    if now_h - newest > MAX_AGE_H: return None
    hs, us, vs = [], [], []
    for h in range(first_hour(now_h), newest):   # (the hour after must be on file too)
        k = h - a
        if h % STEP or k < 1 or k + 1 >= len(good) or not covered[k]: continue
        w = slice(k - 1, k + 2); c = good[w].sum(0); ok = c >= 2
        if ok.sum() < currents.DAY_MIN_CELLS: continue
        m = lambda A: np.where(ok, np.nansum(np.where(good[w], A[w], 0), 0) / np.maximum(c, 1), np.nan)
        hs.append(h); us.append(currents.pack(m(U))); vs.append(currents.pack(m(V)))
    if not hs: return None
    return newest, {"name": name, "lat0": round(float(lat[0]), 6), "lon0": round(float(lon[0]), 6), "dlat": round(float(np.diff(lat).mean()), 7),
                    "dlon": round(float(np.diff(lon).mean()), 7), "nx": len(lon), "ny": len(lat), "h": hs, "u": us, "v": vs}


def record(ds):
    with np.load(os.path.join(IN, f"hfr_{ds}.npz")) as z:
        return unpack(z)


def unpack(z):
    lat, lon = z["lat"], z["lon"]; shape = (-1, len(lat), len(lon))
    un = lambda x: np.where(x == -128, np.nan, x.astype("float32")).reshape(shape)
    return int(z["h0"]), lat, lon, un(z["u"]), un(z["v"])


def readings(z, built, run):
    """Read the marks and their map window from one snapshot. Values here are in m/s."""
    if "got" not in z: return None
    got, at = z["got"], float(z["at"].item())
    if got.ndim != 1 or not len(got) or got.dtype.kind not in "iu": return None
    got = got.tolist()
    if got != sorted(set(got)): return None
    # A file from before the map's own samples has only whole cm/s: not enough (below), and it says nothing of which map it goes with.
    if "map_run" not in z or not run or z["map_run"].item() != run or not built <= at <= check.NOW.timestamp(): return None
    h0, lat, lon, U, V = unpack(z)
    if got[0] < h0 or got[-1] >= h0 + len(U): return None
    end = got[-1] + 1
    start = max(h0, end - 25)
    U, V = (x[start - h0:end - h0].astype("float64") / 100 for x in (U, V))
    samples = fc.map_samples(z, len(lat) * len(lon))
    if min(samples) < start or max(samples) >= end or not set(got).intersection(range(start, end)) <= samples.keys(): return None
    # An hour on file only in whole cm/s can pass a speed check its real reading fails (120.4 is 120), and so count toward the day's average.
    rough = sum(h not in samples and bool((np.isfinite(U[h - start]) | np.isfinite(V[h - start])).any()) for h in range(start, end))
    if rough: raise RuntimeError(f"{rough} of its hours are on file only rounded")
    for h, pair in samples.items():
        U[h - start], V[h - start] = pair.reshape(2, len(lat), len(lon))
    return got, start, lat, lon, U, V


def freshen(now_h):
    """plans/radar-late-reading.md: a radar grid of currents.json whose own read failed this run ("reused", or left out) is made again from the
    record when that holds a newer covered hour. No request to NOAA. A grid read fresh this run stays even if older: quality control may have
    taken its newest hour back, and for the same reason "now" only averages hours the forecast step read this run. The same sums as a
    download (currents.grid), and the same rules as the publish check, or the grid stays as it is."""
    path = os.path.join(os.path.dirname(OUT), "currents.json")
    if not os.path.exists(path): return
    run = fc.map_run(path)
    with open(path) as f: d = json.load(f)
    radar = {g["name"]: g for g in d["grids"] if not g.get("model")}; made = 0
    built = dt.datetime.fromisoformat(d["built"].replace("Z", "+00:00")).timestamp()   # when this run's readings step wrote it
    for name, ds, _, _ in fc.GRIDS:
        old = radar.get(name)
        if old and not old.get("reused"): continue
        try:
            with np.load(os.path.join(IN, f"hfr_{ds}.npz")) as z:
                window = readings(z, built, run)
            if not window: print(f"currents: {name} stays as it is: the forecast step didn't read that radar this run either"); continue
            got, h0, lat, lon, U, V = window
            n = len(U)
            T, J, I = (x.ravel() for x in np.meshgrid(np.arange(n), np.arange(len(lat)), np.arange(len(lon)), indexing="ij"))
            times = np.array([dt.datetime.fromtimestamp((h0 + k) * H, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for k in range(n)])
            g = currents.grid(name, pd.DataFrame({"time": times[T], "latitude": lat[J], "longitude": lon[I], "water_u": U.ravel(), "water_v": V.ravel()}))
            end = lambda x: int(dt.datetime.fromisoformat(x["nowEnd"].replace("Z", "+00:00")).timestamp() // H)
            if not {end(g) - k for k in range(g["nowHours"])} <= set(got) or not 0 <= now_h - end(g) <= MAX_NOW_H or (old and end(g) <= end(old)): continue
            if polite.ndbc_only(): g["src"] = "dods.ndbc.noaa.gov"
            if not check.valid_radar(g): raise RuntimeError("the publish check would refuse it")
            radar[name] = g; made += 1
            print(f"currents: {name} made again from the forecast's record: {old['nowEnd'] if old else 'no grid'} is now {g['nowEnd']} (its own read failed this run)")
        except Exception as e:  # noqa: BLE001   (one grid failing doesn't cost the other)
            print(f"currents: {name} not made again from the record ({e})")
    if not made or fc.map_run(path) != run: return
    was = dict(d); d["grids"] = [radar[name] for name, *_ in fc.GRIDS if name in radar] + [g for g in d["grids"] if g.get("model")]
    d["source"] = "NOAA/Scripps HF radar (IOOS HFRNet)" + (" via NOAA NDBC THREDDS" if polite.ndbc_only() else "")
    def passes(x):
        try: return not check.check_currents(x)
        except Exception: return False  # noqa: BLE001
    if passes(was) and not passes(d): print("currents: the readings stay as they were: with the new map the file would fail the publish check"); return
    tmp = path + ".new"
    try:
        with open(tmp, "w") as f: json.dump(d, f, separators=(",", ":"))
        os.replace(tmp, path)   # whole or not at all
    finally:
        if os.path.exists(tmp): os.remove(tmp)


def main(now_h=None):
    now_h = now_h or int(dt.datetime.now(dt.timezone.utc).timestamp() // H); grids, newest = [], []
    try: freshen(now_h)
    except Exception as e: print(f"::warning::Currents: the readings stay as they were ({e})")  # noqa: BLE001
    for name, ds, _, _ in fc.GRIDS:
        try:
            got = maps(name, *record(ds), now_h)
            if got is None: raise RuntimeError("nothing recent in the record")
            newest.append(got[0]); grids.append(got[1])
        except Exception as e:  # noqa: BLE001   (one grid failing doesn't cost the other)
            print(f"::warning::Past currents: no {name} grid this run ({e})")
    if os.path.exists(OUT): os.remove(OUT)   # never an older run's days under this run's name
    if not grids: print("::warning::No past currents this run: the Currents button goes without its past days"); return
    out = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "step": STEP, "newest": max(newest), "grids": grids,
           "src": "NOAA/Scripps HF radar (IOOS HFRNet), 3-hour averages"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True); json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print(f"wrote pastcur.json: {os.path.getsize(OUT) // 1024} KB, " + ", ".join(f"{g['name']} {len(g['h'])} maps" for g in grids))


if __name__ == "__main__":
    main()
    sys.exit(0)
