"""NASA's own copy of the gap-free temperature blend (MUR), for when NOAA's West Coast servers can't deliver it (Dec 24, 2026; the spec's
"NASA's own copy of the gap-free temperature blend (MUR): the requirement"). fetch.py uses it only after its own m_mur download has
failed, and only with SFC_MUR_NASA=1. l3s_nasa.py does the work (catalog, login, time limit, what may replace what); this file says
what the map is and reads it.

The data: JPL MUR L4 v4.1 (doi.org/10.5067/GHGMR-4FJ04), made by NASA JPL and kept by NASA's PO.DAAC: the very files NOAA's ERDDAP serves
as jplMURSST41. One map a day for the whole world on a 0.01 degree grid, 89.99 S going north, analysed_sst in kelvin, land empty. NASA's
OPeNDAP server cuts out our box and every second cell, as fetch.py asks NOAA for it. NASA open data, free for commercial use; the
map's credit, NASA JPL MUR, is the same either way. Written as the CSV NOAA's ERDDAP gives (degree_C).

    python3 mur_nasa.py --probe DIR NOAA.csv    read-only: NASA's days beside a NOAA copy of the same days -> DIR/summary.json
"""
import datetime as dt, json, math, os, re, sys, urllib.parse
import numpy as np
from big_cfg import LON0, LAT0, LON1, LAT1
import pace
from l3s_nasa import Damaged, NasaError, TimesUp, _one, in_order, stand_in, why

SWITCH = "SFC_MUR_NASA"
SHORT_NAME = "MUR-JPL-L4-GLOB-v4.1"
FEED, HOUR = "m_mur", "09"
MAX_BYTES = 20_000_000               # a day's box is under 1 MB; more means the box was ignored
STEP, STRIDE = 0.01, 2
T_MIN, T_MAX = 5.0, 35.0             # degrees C, all but the coldest and warmest 1% of the water
MED_MIN, MED_MAX = 9.0, 28.0         # and the day's median
MIN_WATER = 0.69                     # the blend has no gaps: every real day had a value on 70.1% of the box (35,658 of 50,851 cells, Dec 18 to 23, 2026); the rest is land
ENOUGH = 5                           # of 6: a shorter set could share no day with an older sharp map, and big_model.py needs one, so our full copy is better
MAX_DAY_H = 132                      # no chart without the blend, so NASA's copy may be as old as NOAA's can get: 72 hours kept, its newest day up to 60 hours old when downloaded
LATE_H = 54                          # as in l3s_nasa.py: a day is posted about 33 hours after it begins, stamped 09:00
HEADER = "time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n"
NAME = re.compile(r"(\d{8})090000-JPL-L4_GHRSST-SSTfnd-MUR-GLOB-v02\.0-fv04\.1")
# the box, on the grid's cell centers (89.99 S going north, 179.99 W going east)
I0, I1 = round((LAT0 + 89.99) / STEP), round((LAT1 + 89.99) / STEP)
J0, J1 = round((LON0 + 179.99) / STEP), round((LON1 + 179.99) / STEP)
NY, NX = (I1 - I0) // STRIDE + 1, (J1 - J0) // STRIDE + 1

def cut_url(url, i0, i1, j0, j1, k):
    la, lo = f"[{i0}:{k}:{i1}]", f"[{j0}:{k}:{j1}]"
    return f"{url}.dap.nc4?dap4.ce=" + urllib.parse.quote(f"/time;/lat{la};/lon{lo};/analysed_sst[0:1:0]{la}{lo}", safe="")

def cut_parts(i0, i1, j0, j1, k):
    """The same cells for nasa_files.py."""
    return [("time", None), ("lat", ((i0, i1, k),)), ("lon", ((j0, j1, k),)), ("analysed_sst", (slice(0, 1), (i0, i1, k), (j0, j1, k)))]

def box_url(url): return cut_url(url, I0, I1, J0, J1, STRIDE)
def parts(): return cut_parts(I0, I1, J0, J1, STRIDE)

def read_box(path, day, glat, glon):
    """A day's box -> degrees C on the grid glat x glon, land empty (baja_nasa.py too). Anything not as the contract says is an error, never a guess."""
    import h5py
    try:
        with h5py.File(path, "r") as f:
            la, lo, t = (np.asarray(f[k][...], float).reshape(-1) for k in ("lat", "lon", "time")); s = f["analysed_sst"]
            unit, scale, off, fill = str(_one(s, "units", "")).lower(), _one(s, "scale_factor"), _one(s, "add_offset"), _one(s, "_FillValue")
            tunit, raw = str(_one(f["time"], "units", "")), np.asarray(s[...])
    except TimesUp: raise
    except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged or different file
        raise Damaged(f"unreadable file ({type(e).__name__})") from None
    if unit != "kelvin" or None in (scale, off, fill): raise NasaError(f"temperature isn't packed kelvin (units {unit!r})")
    if not np.issubdtype(raw.dtype, np.integer): raise NasaError("temperature isn't packed kelvin (already unpacked)")
    ny, nx = len(glat), len(glon)
    if len(la) != ny or len(lo) != nx or not in_order(ny, nx, raw): raise NasaError(f"wrong size {len(la)} x {len(lo)}")
    if not (np.abs(la - glat).max() <= 0.002 and np.abs(lo - glon).max() <= 0.002):
        raise NasaError(f"the grid isn't where it should be ({la[0]:.2f} to {la[-1]:.2f}, {lo[0]:.2f} to {lo[-1]:.2f})")
    if not tunit.startswith("seconds since 1981-01-01") or len(t) != 1: raise NasaError(f"unexpected time ({tunit!r})")
    if pace.iso(dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(seconds=t[0]))[:10] != day[:10]: raise NasaError("the file is for another day")
    raw = raw.reshape(ny, nx)
    return np.where(raw == fill, np.nan, raw * float(scale) + float(off) - 273.15)

def read_day(path, day):
    """A day's box -> CSV lines, as NOAA's ERDDAP writes them."""
    glat, glon = LAT0 + STEP * STRIDE * np.arange(NY), LON0 + STEP * STRIDE * np.arange(NX)
    c = read_box(path, day, glat, glon); w = c[np.isfinite(c)]
    if w.size < MIN_WATER * c.size: raise NasaError(f"only {w.size} of {c.size} cells have a temperature")
    if not (T_MIN <= np.percentile(w, 1) and np.percentile(w, 99) <= T_MAX and MED_MIN <= np.median(w) <= MED_MAX):
        raise NasaError(f"temperatures out of range ({w.min():.1f} to {w.max():.1f} C)")
    lat, lon = [f"{x:.2f}" for x in glat], [f"{x:.2f}" for x in glon]
    return [f"{day},{lat[i]},{lon[j]},{'NaN' if math.isnan(c[i, j]) else format(c[i, j], '.3f')}\n" for i in range(NY) for j in range(NX)]

def compare(nasa_csv, noaa_csv):
    """The proof the requirement asks for: the two copies of the same days, cell by cell, land included."""
    import pandas as pd
    a, b = (pd.read_csv(p, skiprows=[1]) for p in (nasa_csv, noaa_csv))
    for x in (a, b): x["i"] = np.rint(x.latitude * 100).astype(int); x["j"] = np.rint(x.longitude * 100).astype(int)
    out = {"days": {}, "nasa_days": sorted(a.time.unique()), "noaa_days": sorted(b.time.unique())}
    for t in sorted(set(a.time) & set(b.time)):
        m = a[a.time == t].merge(b[b.time == t], on=["i", "j"]); wa, wb = m.analysed_sst_x.notna(), m.analysed_sst_y.notna()
        diff = (m.analysed_sst_x - m.analysed_sst_y)[wa & wb].abs()
        out["days"][t[:10]] = {"cells_nasa": int((a.time == t).sum()), "cells_noaa": int((b.time == t).sum()), "same_place": len(m), "water_nasa": int(wa.sum()), "water_noaa": int(wb.sum()),
                               "water_both": int((wa & wb).sum()), "nasa_C": [round(float(x), 2) for x in m.analysed_sst_x.quantile([0, .01, .5, .99, 1])] if wa.any() else None,
                               "within_0.01C": round(float((diff <= 0.01).mean()), 4) if len(diff) else None, "worst_C": round(float(diff.max()), 3) if len(diff) else None,
                               "middle_C": round(float((m.analysed_sst_x - m.analysed_sst_y)[wa & wb].median()), 3) if len(diff) else None}
    # NASA works recent days out again as more satellite passes come in, so a copy taken a day earlier differs there, most on its newest
    # day (Dec 24, 2026: the oldest shared day equal to the last digit, the newest up to 1.5 C apart). Places and coast must match on every
    # day, the oldest shared day in its temperatures too, and no day may be off as a whole.
    d = list(out["days"].values())
    out["pass"] = len(d) >= 3 and all(x["same_place"] == x["cells_nasa"] == x["cells_noaa"] and x["water_both"] == x["water_nasa"] == x["water_noaa"] > 0 and abs(x["middle_C"]) <= 0.3 for x in d) and d[0]["within_0.01C"] >= 0.99
    return out

def probe(outdir, noaa):
    os.makedirs(outdir, exist_ok=True); csv = os.path.join(outdir, "m_mur_nasa.csv"); s = {"checked": pace.iso(dt.datetime.now(dt.timezone.utc)), "pass": False}
    try:
        stand_in(csv, None, False, {}, src=sys.modules[__name__])
        try: via = json.load(open(os.path.join(os.path.dirname(noaa), "status.json")))["m_mur"].get("via")
        except (OSError, ValueError, KeyError): via = None
        if via: s["note"] = "the copy in hand is NASA's own: nothing to compare with"
        elif os.path.exists(noaa): s.update(compare(csv, noaa))
        else: s["note"] = "no NOAA copy to compare with"
    except Exception as e: s["error"] = why(e)  # noqa: BLE001
    json.dump(s, open(os.path.join(outdir, "summary.json"), "w"), indent=1); print(json.dumps(s, indent=1)); return s

if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    sys.exit(0 if probe(sys.argv[2], sys.argv[3]).get("pass") else 1)
