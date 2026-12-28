"""Baja's temperature map from NASA instead of NOAA's West Coast server (Dec 28, 2026; the spec's "Stop asking NOAA's West Coast server:
the requirement"). Off unless SFC_BAJA_NASA=1.

The data is the very blend the main chart uses (mur_nasa.py: JPL MUR), its newest day only, over Baja's box, every third cell (0.03 degrees),
the cells baja.py used to get from NOAA's copy. fetch.py calls update() at its end, because that step alone has NASA's login; the map is left
in in/baja_mur.npz, which rides from build to build, and baja.py draws from it later in the build without asking anyone.

NASA is asked for the map only when its catalog (the answer the main chart's blend already got) lists a newer day than the one in hand, or that
day posted again. A day refused for what is in it is asked for again only when it is posted again. Any failure leaves the copy as it was."""
import datetime as dt, os, sys, tempfile, urllib.parse
import numpy as np
import l3s_nasa, mur_nasa, pace
from l3s_nasa import NasaError, why

SWITCH = "SFC_BAJA_NASA"
SHORT_NAME, FEED, HOUR, NAME = mur_nasa.SHORT_NAME, "baja", mur_nasa.HOUR, mur_nasa.NAME
FILE = "baja_mur.npz"
MAX_BYTES = mur_nasa.MAX_BYTES
BUDGET_S, MIN_S = 60, 20             # seconds for all of it; not started with less than MIN_S left
STEP, STRIDE = 0.01, 3
F_MIN, F_MAX = 45.0, 100.0           # degrees F, all but the coldest and warmest 1% of the water (the Sea of Cortez reaches 90 in August)
WATER = (0.65, 0.77)                 # share of the box with a temperature: 70.7% every day looked at; the rest is land
LAT0, LAT1, LON0, LON1 = 21.9, 31.95, -118.8, -108.9   # baja.py's BOX
I0, I1 = round((LAT0 + 89.99) / STEP), round((LAT1 + 89.99) / STEP)
J0, J1 = round((LON0 + 179.99) / STEP), round((LON1 + 179.99) / STEP)
NY, NX = (I1 - I0) // STRIDE + 1, (J1 - J0) // STRIDE + 1
GLAT, GLON = np.round(LAT0 + STEP * STRIDE * np.arange(NY), 4), np.round(LON0 + STEP * STRIDE * np.arange(NX), 4)

def box_url(url): return mur_nasa.cut_url(url, I0, I1, J0, J1, STRIDE)
def parts(): return mur_nasa.cut_parts(I0, I1, J0, J1, STRIDE)

def read(path, day):
    """The map in degrees F, land empty."""
    F = mur_nasa.read_box(path, day, GLAT, GLON) * 9 / 5 + 32; w = F[np.isfinite(F)]
    if not WATER[0] * F.size <= w.size <= WATER[1] * F.size: raise NasaError(f"{w.size} of {F.size} cells have a temperature")
    if not (F_MIN <= np.percentile(w, 1) and np.percentile(w, 99) <= F_MAX): raise NasaError(f"temperatures out of range ({w.min():.1f} to {w.max():.1f} F)")
    return F

def save(path, lat, lon, F, day, updated, got):
    tmp = path + ".part"
    with open(tmp, "wb") as f: np.savez_compressed(f, lat=lat, lon=lon, F=F.astype("f4"), day=day, updated=updated, got=got)
    os.replace(tmp, path)

def load(path):
    """{lat, lon, F, day, updated, got} or None. got: when it was downloaded."""
    try:
        with np.load(path, allow_pickle=False) as z: o = {k: z[k] for k in ("lat", "lon", "F")}; o.update({k: str(z[k]) for k in ("day", "updated", "got")})
        dt.date.fromisoformat(o["day"]); dt.datetime.strptime(o["got"], "%Y-%m-%dT%H:%MZ")
        return {**o, **{k: o[k].astype(float) for k in ("lat", "lon", "F")}} if o["F"].shape == (NY, NX) == (len(o["lat"]), len(o["lon"])) else None
    except Exception: return None  # noqa: BLE001 - whatever is wrong with it, it is no copy

def update(folder, refused, env, now, budget=BUDGET_S, http=None):
    """-> what was done, in words. Raises NasaError when it failed; the copy in hand is untouched then. `refused`: {day: updated}, kept by the caller."""
    user, pw = env.get("EARTHDATA_USERNAME", ""), env.get("EARTHDATA_PASSWORD", ""); path = os.path.join(folder, FILE); have = load(path); me = sys.modules[__name__]
    try:
        if budget < MIN_S: raise NasaError("no time left this build")
        if not (user and pw): raise NasaError("no Earthdata login set")
        with l3s_nasa.wall(min(budget, BUDGET_S)), tempfile.TemporaryDirectory() as tmp:
            http, clock = http or pace.default_http(), pace.Clock(min(budget, BUDGET_S))
            listed = l3s_nasa.listed.pop(SHORT_NAME, None) or l3s_nasa.catalog(now, http, clock, me)
            for k in set(refused) - {d["day"] for d in listed}: del refused[k]
            days = [d for d in listed if refused.get(d["day"]) != d["updated"]]
            if not days: raise NasaError("NASA lists no day we can use")
            d = days[-1]
            if have and (d["day"][:10] < have["day"] or (d["day"][:10], d["updated"]) == (have["day"], have["updated"])): return f"the copy in hand ({have['day']}) is NASA's newest"
            if l3s_nasa.too_old(d["day"], now, mur_nasa.MAX_DAY_H): raise NasaError(f"NASA's newest day ({d['day'][:10]}) is over {mur_nasa.MAX_DAY_H} hours old")
            l3s_nasa.ensure_h5py(clock); p = os.path.join(tmp, "d.nc4")
            l3s_nasa.get_box(me, d, p, pace.get_token(user, pw, http, clock), http, clock)
            try: F = read(p, d["day"])
            except l3s_nasa.Damaged: raise
            except NasaError: refused[d["day"]] = d["updated"]; raise
            save(path, GLAT, GLON, F, d["day"][:10], d["updated"], now.strftime("%Y-%m-%dT%H:%MZ"))
            return f"{d['day'][:10]}, {np.nanmin(F):.1f} to {np.nanmax(F):.1f} F"
    except Exception as e:  # noqa: BLE001
        raise NasaError(why(e, user, pw)) from None
