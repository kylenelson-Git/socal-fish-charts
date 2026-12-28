"""GOES-West's hourly sea temperatures from NOAA's public archive on Amazon, for goes.py (Dec 28, 2026; the spec's "GOES-West from NOAA's Amazon
archive: the requirement"). Off unless SFC_GOES_AWS=1; then the West Coast server isn't asked for them.

The data: NOAA's own ABI sea surface temperature, product ABI-L2-SSTF, bucket noaa-goes18, no login, U.S. public domain. One file an hour of
the whole disk (32 MB), posted about 3 minutes after the hour. Only the blocks over our chart are read (HTTP ranges, about 2 MB, n21_aws.py's
reader). Each cell of the sharp map's 0.02-degree grid takes the satellite pixel whose center is nearest. The West Coast server had
the same satellite's looks worked out by NOAA's ACSPO, so prove() sets the two side by side on a day already in hand before this one is used.

Written as the file big_model.py has always read: hours x lat x lon, degrees C, quality 5 where the archive says "good" and 0 elsewhere.
An hour is left out when its picture is broken: NOAA sometimes posts one whose clouds were never masked, every pixel marked good and clouds of
0 C among them (Dec 21, 2026, 18:00 UTC)."""
import concurrent.futures as cf, datetime as dt, io, json, multiprocessing, os, re, tempfile, types, urllib.parse
import numpy as np
from big_cfg import LAT0, LAT1, LON0, LON1
import n21_aws

HOST, PRODUCT = "https://noaa-goes18.s3.amazonaws.com/", "ABI-L2-SSTF"
NAME = re.compile(r"OR_ABI-L2-SSTF-M\d+_G18_s(\d{4})(\d{3})(\d{2})\d{5}_e\d{14}_c(\d{14})\.nc$")
WORKERS, LIST_S, MIN_S = 4, 20, 15
STEP = 0.02
LATS = np.round(LAT1 + 0.01 - STEP * np.arange(round((LAT1 - LAT0) / STEP) + 2), 2)   # north first, the sharp map's cell centers
LONS = np.round(LON0 - 0.01 + STEP * np.arange(round((LON1 - LON0) / STEP) + 2), 2)
def ocean():
    """Our cells that are ocean: the chart's water (b_sea.npy, 0.01 degree) without the Salton Sea. Every check below looks at these only."""
    s = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "b_sea.npy")); la, lo = np.meshgrid(LATS, LONS, indexing="ij")
    i, j = np.rint((la - LAT0) / 0.01).astype(int), np.rint((lo - LON0) / 0.01).astype(int); ok = (i >= 0) & (i < s.shape[0]) & (j >= 0) & (j < s.shape[1])
    out = np.zeros(la.shape, bool); out[ok] = s[i[ok], j[ok]]; return out & ~((la > 32.9) & (lo > -116.6))
SEA = ocean()
C_MIN, C_MAX = 5.0, 36.0     # degrees C, all but the coldest and warmest 1% of an hour's good looks
MASK_MAX = 0.99              # of the ocean in the box: a picture that calls more than this good has no cloud mask (the clearest hour looked at: 0.83)
JUMP = 0.4                   # or one that calls this much more of it good than the hour before and the hour after (the one there is, at the ends of a day)
TRIES = 2                    # old days prove_days() sets beside Amazon's in one build
PROOF = 2                    # raise it to make prove_days() decide again
FILE_S, PROVE_S = 20, 45     # seconds: one hour's file, the whole comparison
LOST_H = 72                  # a day this long over is closed even when hours were lost to the connection
LATE_H = 30                  # hours after a day's end when it is closed even with an hour missing (before that, FINAL_H and all 24 hours: goes.py)
SAME_C, SAME_SEEN, SAME_MIN = 0.4, 0.4, 2000   # prove(): the middle difference (C) once each hour is matched, the share of the old source's looks also seen, and how many it takes to say

class GoesError(Exception): pass

def one(a, k):
    v = np.ravel(a[k])[0]; return v.decode() if isinstance(v, bytes) else v

def names(x):
    """What a table's rows and columns are called in the file ("" when it doesn't say)."""
    return [next(iter(a.keys()), "").strip("/") for a in x.dims]

def pixels(h):
    """The row and column of the satellite pixel nearest each cell of our grid, by the file's own projection (GOES-R Product User Guide, vol. 3, 5.1.2.8)."""
    p = h["goes_imager_projection"].attrs
    if one(p, "sweep_angle_axis") != "x" or one(p, "grid_mapping_name") != "geostationary": raise GoesError("unexpected projection")
    a, b, H, l0 = float(one(p, "semi_major_axis")), float(one(p, "semi_minor_axis")), float(one(p, "perspective_point_height")) + float(one(p, "semi_major_axis")), np.radians(float(one(p, "longitude_of_projection_origin")))
    la, lo = np.meshgrid(np.radians(LATS), np.radians(LONS), indexing="ij")
    c = np.arctan((b / a) ** 2 * np.tan(la)); r = b / np.sqrt(1 - (1 - (b / a) ** 2) * np.cos(c) ** 2)
    x, y, z = H - r * np.cos(c) * np.cos(lo - l0), -r * np.cos(c) * np.sin(lo - l0), r * np.sin(c)
    out = []
    for name, angle in (("y", np.arctan(z / x)), ("x", np.arcsin(-y / np.sqrt(x * x + y * y + z * z)))):
        t = h[name].attrs; k = np.rint((angle - float(one(t, "add_offset"))) / float(one(t, "scale_factor"))).astype(int)
        if k.min() < 0 or k.max() >= h[name].shape[0]: raise GoesError("the picture doesn't cover the chart")
        out.append(k)
    return out

def read_file(f, at=None):
    """An open file -> (degrees C, good or not) on our grid. Anything not as the contract says is an error, never a guess. at: the hour it should be of, "2026-12-25T18"."""
    import h5py
    with h5py.File(f, "r") as h:
        if one(h.attrs, "platform_ID") != "G18": raise GoesError("not a GOES-18 file")
        said = str(one(h.attrs, "time_coverage_start")) if "time_coverage_start" in h.attrs else ""
        if not re.match(r"\d{4}-\d\d-\d\dT\d\d:", said): raise GoesError("doesn't say its own time")
        if at and said[:13] != at: raise GoesError(f"a picture of {said[:16]}")
        s, d = h["SST"], h["DQF"]; flags = str(one(d.attrs, "flag_meanings")).split()
        if one(s.attrs, "units") != "K" or not flags or not flags[0].startswith("good"): raise GoesError("unexpected units or flags")
        if s.shape != d.shape or s.shape != (h["y"].shape[0], h["x"].shape[0]): raise GoesError(f"unexpected shape {s.shape}")
        if any(names(x) not in (["y", "x"], ["", ""]) for x in (s, d)) or any(int(h[n][0]) != 0 or int(h[n][-1]) != h[n].shape[0] - 1 for n in "yx"): raise GoesError("rows and columns in another order")   # (the disk is square, so its shape can't tell)
        i, j = pixels(h); a, b = i.min(), j.min(); box = (slice(a, i.max() + 1), slice(b, j.max() + 1))
        raw, q = s[box][i - a, j - b], d[box][i - a, j - b]
        c = np.where(raw == one(s.attrs, "_FillValue"), np.nan, raw * float(one(s.attrs, "scale_factor")) + float(one(s.attrs, "add_offset")) - 273.15)
    has = np.isfinite(c); good = (q == 0) & has; sea = good & SEA
    if has[SEA].mean() < 0.5: raise GoesError(f"only {has[SEA].mean():.0%} of the ocean has a temperature")   # (cloudy water has one too, marked not good)
    if sea.sum() > MASK_MAX * (has & SEA).sum(): raise GoesError("clouds aren't masked")
    if sea.sum() >= 200 and not (np.percentile(c[sea], 1) >= C_MIN and np.percentile(c[sea], 99) <= C_MAX): raise GoesError(f"temperatures out of range ({c[sea].min():.0f} to {c[sea].max():.0f} C)")
    return c.astype("f4"), good

def read_one(job):
    """-> (hour, the error or None, was it the connection). In a process of its own: h5py reads one file at a time in each."""
    import l3s_nasa
    hour, key, size, host, keep = job; m = NAME.search(key); at = f"{dt.date(int(m[1]), 1, 1) + dt.timedelta(days=int(m[2]) - 1)}T{hour:02d}"
    for last in (False, True):   # a connection dropped part-way gets a second try
        f = n21_aws.Remote(host + key, size)
        try:
            with l3s_nasa.wall(FILE_S): c, good = read_file(io.BufferedReader(f, 1 << 16), at)
            try: np.savez(keep, c=c, good=good)
            except OSError as e: return hour, f"couldn't be saved ({type(e).__name__})", True   # a full disk isn't the picture's fault
            return hour, None, False
        except l3s_nasa.TimesUp: return hour, "too slow", True
        except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged file
            say = (str(e) if isinstance(e, (GoesError, n21_aws.N21Error)) else type(e).__name__)[:120]
            net = f.net and not isinstance(e, GoesError)
            if last or not net: return hour, say, net

def listing(day, host):
    """{hour: (key, size)} of a UTC day, the newest posting of each. One request."""
    d = dt.date.fromisoformat(day); q = {"list-type": "2", "prefix": f"{PRODUCT}/{d.year}/{d.timetuple().tm_yday:03d}/"}
    body = n21_aws.http_get(host + "?" + urllib.parse.urlencode(q), timeout=LIST_S).decode("utf-8", "replace"); best = {}
    if "<ListBucketResult" not in body: raise GoesError("the archive's listing is unreadable")
    for key, size in re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", body, re.S):
        m = NAME.search(key)
        if m and (int(m[1]), int(m[2])) == (d.year, d.timetuple().tm_yday) and int(size) > 0 and (m[3] not in best or m[4] > best[m[3]][2]): best[m[3]] = (key, int(size), m[4])
    return {int(h): (k, z) for h, (k, z, _) in sorted(best.items())}

def load(path, day=None):
    """{hour: (C, good)} of a file this module wrote, or of the old source's on the same cells. day: hours of any other date are left out."""
    from scipy.io import netcdf_file
    f = netcdf_file(path, "r", mmap=False); v = {k: np.array(f.variables[k].data) for k in ("time", "latitude", "longitude", "sea_surface_temperature", "quality_level")}; f.close()
    i = np.rint((LATS[0] - v["latitude"].astype(float)) / STEP).astype(int); j = np.rint((v["longitude"].astype(float) - LONS[0]) / STEP).astype(int); oi, oj = (i >= 0) & (i < len(LATS)), (j >= 0) & (j < len(LONS)); out = {}
    for t, s, q in zip(v["time"], v["sea_surface_temperature"].astype(float), v["quality_level"]):
        at_ = dt.datetime.fromtimestamp(float(t), dt.timezone.utc)
        if day and at_.date().isoformat() != day: continue
        c, g = np.full((len(LATS), len(LONS)), np.nan), np.zeros((len(LATS), len(LONS)), bool); at = np.ix_(i[oi], j[oj]); s = np.where(s > -50, s, np.nan)
        c[at] = s[np.ix_(oi, oj)]; g[at] = q[np.ix_(oi, oj)] == 5; out[at_.hour] = (c, g & np.isfinite(c))
    return out

MINE = b"NOAA's archive on Amazon (goes_aws.py)"
def save(path, day, hours, mine=False):
    """mine: the file says it is Amazon's, for is_mine()."""
    from scipy.io import netcdf_file
    t0 = dt.datetime.fromisoformat(day + "T00:00:00+00:00").timestamp(); hs = sorted(hours); f = netcdf_file(path + ".part", "w")
    if mine: f.source = MINE
    for name, v, kind in (("time", [t0 + 3600 * h for h in hs], "f8"), ("latitude", LATS, "f4"), ("longitude", LONS, "f4")):
        f.createDimension(name, len(v)); x = f.createVariable(name, kind, (name,)); x[:] = v
    f.variables["time"].units = "seconds since 1970-01-01T00:00:00Z"
    x = f.createVariable("sea_surface_temperature", "f4", ("time", "latitude", "longitude")); x[:] = np.stack([hours[h][0] for h in hs]); x.units = "degree_C"
    x = f.createVariable("quality_level", "i1", ("time", "latitude", "longitude")); x[:] = np.stack([np.where(hours[h][1], 5, 0) for h in hs])
    f.close(); os.replace(path + ".part", path)

def is_mine(path):
    """Does this file say it was written from Amazon's pictures? (goes.py, when its list of days is lost)"""
    from scipy.io import netcdf_file
    try: f = netcdf_file(path, "r", mmap=False); got = getattr(f, "source", b""); f.close(); return got == MINE
    except Exception: return False  # noqa: BLE001 - not a file of this module's

def jumps(hours, ended=True):
    """The hours that call far more of the ocean good than their neighbors (on a day still going, not before a later hour is in): a cloud mask lost over part of the chart."""
    share = {h: (g & SEA).sum() / max((np.isfinite(c) & SEA).sum(), 1) for h, (c, g) in hours.items()}
    beside = {h: [share[k[0]] for k in ([k for k in (h + s, h + 2 * s) if k in share] for s in (-1, 1)) if k] for h in hours}   # the next hour each way, or the one after when it is missing
    return [h for h in hours if beside[h] and (ended or h + 1 in share or h + 2 in share) and share[h] > max(beside[h]) + JUMP]

def day(d, path, now, budget, have=None, host=None, final_h=6):
    """Brings one day's file up to date. have: its record from the last build ({"src": "Amazon", "hours", "refused", ...}) or None.
    -> the new record; "hours" 0 and no file when the day has no usable picture. Only hours not in hand are read; an hour refused for what is in it isn't asked for again unless NOAA posts it again."""
    import time, l3s_nasa
    host = host or HOST; end = time.monotonic() + budget; was = have or {}; tried = was.get("src") == "Amazon" or bool(was.get("tried")); have = was if was.get("src") == "Amazon" else {}; mine = bool(have) and os.path.exists(path)
    aside = path[:-3] + ".amazon.nc"   # Amazon's hours of a day whose old copy stays (below), so only the missing ones are asked for
    try: hours = load(path, d) if mine else load(aside, d) if was.get("tried") and os.path.exists(aside) else {}
    except Exception: hours, mine = {}, False  # noqa: BLE001 - a damaged copy: all of it again
    refused = dict(was.get("refused") or {}); bad, lost = [], []
    with l3s_nasa.wall(min(LIST_S, budget)): listed = listing(d, host)
    if not listed: raise GoesError("the archive lists no picture of that day")
    over = (now - dt.datetime.fromisoformat(d + "T00:00:00+00:00")).total_seconds() / 3600 - 24
    todo = [h for h in listed if h not in hours and refused.get(str(h)) != listed[h][0]]
    if todo:
        l3s_nasa.ensure_h5py(types.SimpleNamespace(left=lambda cap=60: max(5, min(cap, end - time.monotonic()))))
        with tempfile.TemporaryDirectory() as tmp:
            done = set(); keep = lambda h: os.path.join(tmp, f"{h}.npz")
            def read(some, workers):
                """Reads them into `hours`. -> False when a file crashed the reader itself."""
                ex = cf.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork"))
                try:
                    for j in cf.as_completed([ex.submit(read_one, (h, *listed[h], host, keep(h))) for h in some], timeout=max(0, stop - time.monotonic())):   # the hard end, without an alarm around the pool (n21_aws.py)
                        h, err, net = j.result(); done.add(h)
                        if err:
                            bad.append(f"{h:02d}:00 {err}")
                            if net: lost.append(h)
                            else: refused[str(h)] = listed[h][0]
                            continue
                        with np.load(keep(h)) as z: hours[h] = (z["c"], z["good"])
                    return True
                except TimeoutError: raise l3s_nasa.TimesUp("time ran out") from None
                except cf.process.BrokenProcessPool: return False
                finally:
                    procs = list((ex._processes or {}).values()); ex.shutdown(wait=False, cancel_futures=True)
                    for p in procs: p.terminate()
                    for p in procs: p.join(1)
            stop = max(end, time.monotonic() + 1)
            try:
                if not read(todo, WORKERS):   # one of them crashed it: the rest one at a time, each in its own process, so only that one is lost
                    for h in [h for h in todo if h not in done]:
                        if not read([h], 1): bad.append(f"{h:02d}:00 the reader crashed"); refused[str(h)] = listed[h][0]
            except l3s_nasa.TimesUp: bad.append("time ran out"); lost.append(-1)   # the rest next build
    odd = jumps(hours, over >= 0)
    for h in odd: del hours[h]; refused[str(h)] = listed.get(h, ("",))[0]; bad.append(f"{h:02d}:00 clouds aren't masked")
    settled = sum(1 for h in range(24) if h in hours or h in listed and refused.get(str(h)) == listed[h][0])
    final = over >= (LOST_H if lost else LATE_H) and (not lost or tried) or over >= final_h and settled == 24   # (never on a first try that lost hours)
    if not have and os.path.exists(path):   # the old source's copy of a day still open: never swapped for one with fewer hours
        try: n = len(load(path, d))
        except Exception: n = 0  # noqa: BLE001
        if n > len(hours):
            if hours and not final: save(aside, d, hours, True)
            elif os.path.exists(aside): os.remove(aside)
            return {"hours": n, "final": final, "tried": True, "refused": refused, "bad": bad[:4] + [f"the old source's {n} hours stay, Amazon has {len(hours)}"]}
    if os.path.exists(aside): os.remove(aside)
    if hours and (todo or odd or not mine): save(path, d, hours, True)
    elif not hours and os.path.exists(path): os.remove(path)
    return {"src": "Amazon", "hours": len(hours), "refused": refused, "bad": bad[:4], "final": final}

def prove(old, new, day=None):
    """The two sources' looks at the same day: {"same", "middle_C", "seen", "both"}, "same" None when they share too little to say."""
    a, b = load(old, day), load(new, day); diff, seen, both = [], 0, 0
    for h in sorted(a):   # every hour the old source had: one Amazon hasn't is water it didn't see
        seen += int((a[h][1] & SEA).sum())
        if h not in b: continue
        ok = a[h][1] & b[h][1] & SEA; both += int(ok.sum())
        if ok.sum() >= 200: x = b[h][0][ok] - a[h][0][ok]; diff.append(np.abs(x - np.median(x)))   # goes_fill.py matches every hour to the sharp map too
    if seen < SAME_MIN: return {"same": None, "both": both}   # the old source saw next to nothing that day
    if both < SAME_SEEN * seen: return {"same": False, "seen": round(both / seen, 2), "both": both}
    if not diff: return {"same": None, "both": both}   # too few looks an hour to match them
    mid = float(np.median(np.concatenate(diff))); return {"same": mid <= SAME_C, "middle_C": round(mid, 2), "seen": round(both / seen, 2), "both": both}

def prove_days(folder, old_days, now, budget, host=None):
    """May Amazon's looks be used? Sets them beside the old source's on its closed days still in hand, once: the answer is kept in
    goes_aws.json. -> (True, False, or None while it can't be said; why). Only True lets them into the map. One day that agrees is enough; "no" takes every day that could be compared, and at least two."""
    import time
    p = os.path.join(folder, "goes_aws.json"); end = time.monotonic() + min(budget, PROVE_S); held, got = "", 0
    try: said = json.load(open(p)); whole = said["v"] == PROOF and all(x["same"] in (True, False, None) for x in said["days"].values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError): whole = False
    if not whole: said = {"v": PROOF, "days": {}}
    if said.get("same") is not None: return said["same"], said["days"]
    for d in [d for d in reversed(old_days) if d not in said["days"]]:
        if got == TRIES: held = held or "more old days to look at"; break   # a no takes every one of them
        if end - time.monotonic() < MIN_S: held = held or "no time left"; break
        with tempfile.TemporaryDirectory() as tmp:
            new = os.path.join(tmp, "new.nc")
            try:
                load(os.path.join(folder, f"goes_{d}.nc"))   # an unreadable one is known before Amazon's day is fetched for it
                came = day(d, new, now, end - time.monotonic(), host=host)
                if not came["hours"]: raise GoesError(f"no picture of {d}")
                says = prove(os.path.join(folder, f"goes_{d}.nc"), new, d)
                if not came["final"] and not says["same"] and "middle_C" not in says: raise GoesError(f"only {came['hours']} hours of {d} came")   # some were lost on the way, and the rest are too few to judge by
                said["days"][d] = says; got += 1
            except Exception as e: held = str(e)[:120] or type(e).__name__; continue  # noqa: BLE001
        if said["days"][d]["same"]: break
    seen = [x["same"] for x in said["days"].values() if x["same"] is not None]
    if any(seen) or len(seen) > 1 and not held: said["same"] = any(seen)
    with open(p + ".part", "w") as f: json.dump(said, f)
    os.replace(p + ".part", p)
    if held and not said.get("same"): return None, f"couldn't be compared with the old source yet ({held})"
    return said.get("same"), said["days"] or "no old day to compare it with"

def old_wanted(folder, old_days, closed):
    """The day the old source is asked for while nothing has passed the comparison and no old day is left to compare (a lone "no" isn't final): the newest closed one not
    compared yet, or None. Without it a lost cache would keep Amazon's looks off the map for good."""
    try: done = set(json.load(open(os.path.join(folder, "goes_aws.json")))["days"])
    except (OSError, ValueError, KeyError, TypeError): done = set()
    return None if set(old_days) - done else max(set(closed) - done, default=None)
