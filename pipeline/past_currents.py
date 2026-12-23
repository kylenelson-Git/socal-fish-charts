"""The last few days of measured surface current for the map's Currents button (web/data/pastcur.json).

Made from the hourly radar record forecast_currents.py already keeps between runs (pipeline/in/hfr_*.npz), so it asks NOAA for
nothing. Every third hour gets a map: the average of that hour and the ones on either side, with the same quality checks as "now"
(currents.py clean()) and the same rule that a cell needs two readings of the three. A cell or an hour the radar didn't cover stays
blank: nothing is filled in, and nothing here is a forecast.

  {"v": 1, "built", "step": 3, "newest": epoch hour, "src",
   "grids": [{"name", "lat0", "lon0", "dlat", "dlon", "nx", "ny", "h": [epoch hours], "u": ["i8:..."], "v": ["i8:..."]}]}

Kept to DAYS Pacific days back, so a phone can line the currents up with a satellite map that is a few days old.
"""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo
import numpy as np
import currents, forecast_currents as fc

HERE = os.path.dirname(os.path.abspath(__file__))
IN, OUT = fc.IN, os.path.join(HERE, "..", "web", "data", "pastcur.json")
DAYS, STEP, H = 5, 3, 3600
MAX_AGE_H = 18          # the forecast's own limit for the radar's newest hour
MIN_SHARE = 0.25        # an hour counts with a quarter of the best hour's coverage or more (currents.py's rule for a covered hour)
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
    z = np.load(os.path.join(IN, f"hfr_{ds}.npz")); lat, lon = z["lat"], z["lon"]; shape = (-1, len(lat), len(lon))
    un = lambda x: np.where(x == -128, np.nan, x.astype("float32")).reshape(shape)
    return int(z["h0"]), lat, lon, un(z["u"]), un(z["v"])


def main(now_h=None):
    now_h = now_h or int(dt.datetime.now(dt.timezone.utc).timestamp() // H); grids, newest = [], []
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
