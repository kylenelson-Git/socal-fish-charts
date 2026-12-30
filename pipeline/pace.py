"""NASA PACE water color: an afternoon fill for the water-color map (Dec 12, 2026). OFF unless SFC_PACE=1.

The spec's "NASA PACE water color: the data contract" is the requirement; in short:
  - product: PACE_OCI_L2_BGC_NRT (NASA OB.DAAC, PACE OCI Level-2 near real time, about 1 km), chlor_a with its l2_flags.
    Near real time is posted 1 to 3 hours after the pass (https://www.earthdata.nasa.gov/technology/near-real-time-data-nrt);
    the Bight's passes are around 11:40 AM to 1:30 PM Pacific.
  - license: NASA open data, free for corporate use (https://earthdata.nasa.gov/learn/articles/nasa-earth-science-data-yours-use-fully-and-without-restrictions,
    https://www.earthdata.nasa.gov/learn/use-data/data-use-policy). Credit: CREDIT below.
  - found through NASA's catalog (CMR, no login), downloaded with an Earthdata Login token: each run asks for one with the
    login (find_or_create_token, https://urs.earthdata.nasa.gov/documentation/for_users/user_token) and sends it as a Bearer
    header (https://urs.earthdata.nasa.gov/documentation/for_users/data_access/python_user_token_script); the header is
    dropped when NASA redirects to another host (the file store). The login comes from EARTHDATA_USERNAME and
    EARTHDATA_PASSWORD in the environment only, and is never written or printed (scrub()).
  - at most MAX_NEW granules a run, newest first, each 10 to 18 MB; the whole step keeps to BUDGET_S seconds.
  - each granule's clear pixels are averaged (in log10) onto a 0.0225-degree lattice over the chart box and written to
    in/pace/g/<granule>.csv; they are joined into in/pace/v_PC.csv, which big_chl.py reads as the afternoon satellite "PC"
    when SFC_PACE=1. Granules are kept MAX_AGE_D days.
  - anything wrong (no login, a refused login, NASA down or slow, a corrupt file) prints ONE line, keeps the granules
    already read (the last good copy) and returns 0: PACE never fails the build.

Usage: SFC_PACE=1 python3 pace.py                (what daily.yml runs when the switch is on; writes in/pace/)
       SFC_PACE=1 python3 pace.py --probe DIR    (pace-probe.yml: the newest granules, a summary, DIR/summary.json and a picture)
Needs h5py (netCDF-4 is HDF5) besides numpy.
"""
import base64, datetime as dt, json, math, os, re, socket, sys, time, urllib.error, urllib.parse, urllib.request
import numpy as np
from big_cfg import LON0, LAT0, LON1, LAT1

SWITCH = "SFC_PACE"
SHORT_NAME = "PACE_OCI_L2_BGC_NRT"
CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"
URS_TOKEN = "https://urs.earthdata.nasa.gov/api/users/find_or_create_token"
CREDIT = "NASA Ocean Biology Processing Group, PACE OCI; data from NASA's Ocean Biology DAAC (OB.DAAC)"
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
UA = polite.UA   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
STEP = 0.0225          # the VIIRS filler's lattice (big_chl.py places points by lat/lon, each reaching 0.0114 deg)
MAX_NEW = 30            # granules downloaded per run at most
BACK_D = 12             # the catalog is asked for the last 2 days
MAX_AGE_D = 16         # granules are kept this long (like the other chlorophyll feeds)
STALE_H = 72           # the log says so when the newest granule is older than this
BUDGET_S = 240         # the whole step
MAX_BYTES = 200_000_000
CHL_MIN, CHL_MAX = 0.01, 100.0
MED_MIN, MED_MAX = 0.02, 20.0
# a pixel with any of these NASA flags is dropped; a lattice cell with any CLOUDY pixel is dropped whole
DROP = ("ATMFAIL", "LAND", "HIGLINT", "HILT", "HISATZEN", "STRAYLIGHT", "CLDICE", "COCCOLITH", "HISOLZEN", "LOWLW",
        "CHLFAIL", "NAVWARN", "MAXAERITER", "CHLWARN", "ATMWARN", "NAVFAIL")
CLOUDY = ("CLDICE", "HIGLINT")
HEADER = "time,latitude,longitude,chlor_a\nUTC,degrees_north,degrees_east,mg m^-3\n"
NI = int(round((LAT1 - LAT0) / STEP)); NJ = int(round((LON1 - LON0) / STEP))

class PaceError(Exception):
    pass

def DROP_MASK(bits, names=DROP):
    """the bit mask of the named flags, from {name: bit}"""
    m = 0
    for n in names:
        m |= int(bits.get(n, 0))
    return m

def scrub(text, secrets):
    for s in secrets:
        if s: text = text.replace(s, "***")
    return text

iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
def name_time(name):
    m = re.search(r"\.(\d{8}T\d{6})\.", name)
    return dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc) if m else None

# ---------- the reader ----------
def _attr(obj, k):
    v = obj.attrs.get(k)
    if v is None: return None
    if isinstance(v, (bytes, np.bytes_)): return v.decode("utf-8", "replace")
    if isinstance(v, np.ndarray) and v.dtype.kind in "SO": return " ".join(x.decode() if isinstance(x, bytes) else str(x) for x in v.ravel())
    return v

def read_granule(path):
    """A NASA OCI Level-2 file -> {time, lat, lon, chl (NaN where filled), flags, bits {name: bit}}. PaceError if it isn't one."""
    with open(path, "rb") as f:
        head = f.read(512)
    if head.lstrip()[:1] == b"<" or b"<html" in head.lower():
        raise PaceError("a login page instead of data (Earthdata may need the OB.DAAC application approved for this account)")
    if head[:8] != b"\x89HDF\r\n\x1a\n":
        raise PaceError("corrupt file: not netCDF-4")
    import h5py
    try:
        with h5py.File(path, "r") as f:
            need = {"chlor_a": "geophysical_data/chlor_a", "l2_flags": "geophysical_data/l2_flags",
                    "latitude": "navigation_data/latitude", "longitude": "navigation_data/longitude"}
            for k, p in need.items():
                if p not in f: raise PaceError(f"corrupt file: {k} missing")
            c = f[need["chlor_a"]]; chl = c[()].astype("float64")
            fill = c.attrs.get("_FillValue")
            if fill is not None: chl[chl == float(np.asarray(fill).ravel()[0])] = np.nan
            sf, ao = c.attrs.get("scale_factor"), c.attrs.get("add_offset")
            if sf is not None or ao is not None:
                chl = chl * float(np.asarray(sf if sf is not None else 1.0).ravel()[0]) + float(np.asarray(ao if ao is not None else 0.0).ravel()[0])
            fl = f[need["l2_flags"]]; flags = fl[()].astype("int64") & 0xFFFFFFFF
            masks, meanings = fl.attrs.get("flag_masks"), _attr(fl, "flag_meanings")
            if masks is None or not meanings: raise PaceError("corrupt file: l2_flags has no flag names")
            masks = [int(m) & 0xFFFFFFFF for m in np.asarray(masks).ravel()]; names = meanings.split()
            if len(masks) != len(names): raise PaceError("corrupt file: l2_flags names and masks differ")
            bits = {}
            for n, m in zip(names, masks): bits.setdefault(n, m)
            lat = f[need["latitude"]][()].astype("float64"); lon = f[need["longitude"]][()].astype("float64")
            t = _attr(f, "time_coverage_start")
    except PaceError:
        raise
    except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged file
        raise PaceError(f"corrupt file: {type(e).__name__}") from None
    if not (chl.shape == flags.shape == lat.shape == lon.shape) or chl.ndim != 2:
        raise PaceError("corrupt file: chlor_a, l2_flags, latitude and longitude differ in shape")
    try:
        when = dt.datetime.strptime(str(t)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        raise PaceError("corrupt file: no readable time_coverage_start") from None
    return {"time": when, "lat": lat, "lon": lon, "chl": chl, "flags": flags, "bits": bits}

def grid_granule(path, now=None):
    """Clear pixels averaged (log10) onto the 0.0225-degree lattice over the chart box -> ([(lat, lon, chl)], info)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    g = read_granule(path); t = g["time"]
    if t > now + dt.timedelta(hours=1): raise PaceError(f"time {iso(t)} is in the future")
    if now - t > dt.timedelta(days=MAX_AGE_D): raise PaceError(f"time {iso(t)} is too old (over {MAX_AGE_D} days)")
    lat, lon, chl, flags = g["lat"], g["lon"], g["chl"], g["flags"]
    with np.errstate(invalid="ignore"):
        ci = np.rint((lat - LAT0) / STEP); cj = np.rint((lon - LON0) / STEP)
        inbox = np.isfinite(ci) & np.isfinite(cj) & (ci >= 0) & (ci <= NI) & (cj >= 0) & (cj <= NJ)
        good = inbox & ((flags & DROP_MASK(g["bits"])) == 0) & np.isfinite(chl) & (chl >= CHL_MIN) & (chl <= CHL_MAX)
    cloudy = inbox & ((flags & DROP_MASK(g["bits"], CLOUDY)) != 0)
    key = lambda m: (ci[m].astype(np.int64) * (NJ + 1) + cj[m].astype(np.int64))
    bad_cells = np.unique(key(cloudy)); touched = np.unique(key(inbox))
    k = key(good); v = np.log10(chl[good])
    keep = ~np.isin(k, bad_cells); k, v = k[keep], v[keep]
    rows = []
    if len(k):
        u, inv = np.unique(k, return_inverse=True)
        mean = np.bincount(inv, weights=v) / np.bincount(inv)
        for kk, mv in zip(u, mean):
            i, j = divmod(int(kk), NJ + 1)
            rows.append((round(LAT0 + i * STEP, 5), round(LON0 + j * STEP, 5), float(10 ** mv)))
    med = float(np.median([r[2] for r in rows])) if rows else None
    if len(rows) >= 20 and not (MED_MIN <= med <= MED_MAX):
        raise PaceError(f"median {med:.3g} mg/m3 is outside {MED_MIN}-{MED_MAX}")
    info = {"time": iso(t), "shape": list(chl.shape), "pixels": int(chl.size), "in_box": int(inbox.sum()), "cells": len(touched),
            "clear_cells": len(rows), "clear_share": round(len(rows) / len(touched), 3) if len(touched) else 0.0,
            "min": round(min(r[2] for r in rows), 4) if rows else None, "median": round(med, 4) if rows else None,
            "max": round(max(r[2] for r in rows), 4) if rows else None}
    return rows, info

def write_csv(path, t, rows):
    tmp = path + ".part"
    with open(tmp, "w") as f:
        f.write(HEADER)
        for la, lo, c in rows: f.write(f"{iso(t)},{la:.5f},{lo:.5f},{c:.5f}\n")
        if not rows: f.write(f"{iso(t)},{LAT0:.5f},{LON0:.5f},NaN\n")   # a pass that saw only cloud still counts as a pass
    os.replace(tmp, path)

# ---------- NASA: the token, the catalog, the download ----------
class KeepAuthOnNASA(urllib.request.HTTPRedirectHandler):
    """Follows NASA's redirects, but the Authorization header never leaves NASA's own hosts (the file store is on S3)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        host = (urllib.parse.urlsplit(newurl).hostname or "").lower()
        if new is not None and not (newurl.lower().startswith("https://") and (host == "nasa.gov" or host.endswith(".nasa.gov"))):
            new.remove_header("Authorization")
        return new

def default_http():
    opener = urllib.request.build_opener(KeepAuthOnNASA())
    def call(req, timeout):   # Dec 13, 2026: NASA's hosts get polite.UA, and every request is counted (polite.py)
        host = urllib.parse.urlsplit(req.full_url).hostname or ""
        if not polite.is_provider(host): return opener.open(req, timeout=timeout)
        req.add_header("User-Agent", polite.UA)
        try: r = opener.open(req, timeout=timeout)
        except Exception as e:
            polite.note(host, False, f"{type(e).__name__}: {e}"); raise
        polite.note(host, True); return r
    return call

class Clock:
    def __init__(self, budget): self.end = time.monotonic() + budget
    def left(self, cap=60):
        s = self.end - time.monotonic()
        if s < 5: raise PaceError("timed out (the step's time budget is used up)")
        return min(cap, s)

def get_token(user, pw, http, clock):
    basic = base64.b64encode(f"{user}:{pw}".encode()).decode()
    for method in ("POST", "GET"):
        req = urllib.request.Request(URS_TOKEN, data=b"" if method == "POST" else None, method=method,
                                     headers={"Authorization": "Basic " + basic, "User-Agent": UA})
        try:
            body = http(req, clock.left(30)).read(100_000)
        except urllib.error.HTTPError as e:
            if e.code == 405 and method == "POST": continue
            raise PaceError(f"Earthdata login refused (HTTP {e.code})") from None
        try:
            tok = json.loads(body).get("access_token")
        except ValueError:
            tok = None
        if not tok: raise PaceError("Earthdata login gave no token")
        return tok
    raise PaceError("Earthdata login refused (no method allowed)")

def search(now, http, clock):
    """The newest daytime granules over the chart box from the last BACK_D days: [{name, time, url}], newest first, one per
    granule time (the highest processing version)."""
    q = urllib.parse.urlencode({"short_name": SHORT_NAME, "bounding_box": f"{LON0},{LAT0},{LON1},{LAT1}",
                                "temporal": f"{iso(now - dt.timedelta(days=BACK_D))},", "day_night_flag": "day",
                                "sort_key": "-start_date", "page_size": 50})
    body = http(urllib.request.Request(f"{CMR}?{q}", headers={"User-Agent": UA, "Accept": "application/json"}), clock.left(30)).read(5_000_000)
    try:
        entries = json.loads(body)["feed"]["entry"]
    except (ValueError, KeyError, TypeError):
        raise PaceError("NASA's catalog answered with something unreadable") from None
    best = {}
    for e in entries:
        name = (e.get("producer_granule_id") or e.get("title") or "").strip()
        t = name_time(name)
        if not t or not name.endswith(".nc"): continue
        url = next((l.get("href") for l in e.get("links", []) if str(l.get("rel", "")).endswith("/data#")
                    and str(l.get("href", "")).startswith("https://") and str(l.get("href", "")).endswith(name)), None)
        if not url: continue
        m = re.search(r"\.V(\d+)_(\d+)\.", name); ver = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        if t not in best or ver > best[t]["ver"]: best[t] = {"name": name, "time": t, "url": url, "ver": ver}
    return [best[t] for t in sorted(best, reverse=True)]

def download(url, dest, token, http, clock, most=MAX_BYTES):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "User-Agent": UA})
    try:
        r = http(req, clock.left(60)); n = 0
        with open(dest, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b: break
                n += len(b); f.write(b)
                if n > most: raise PaceError(f"file over {most // 1_000_000} MB")
                clock.left()
    except urllib.error.HTTPError as e:
        raise PaceError(f"NASA answered HTTP {e.code}" + (" (login refused)" if e.code in (401, 403) else "")) from None
    return n

# ---------- one run ----------
def load_status(folder):
    try:
        st = json.load(open(os.path.join(folder, "status.json")))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}

def prune_and_join(folder, now):
    """Drops granules older than MAX_AGE_D days, then joins the rest into v_PC.csv (or removes it). -> (count, newest time)"""
    gdir = os.path.join(folder, "g"); kept = []
    for fn in sorted(os.listdir(gdir)) if os.path.isdir(gdir) else []:
        p = os.path.join(gdir, fn); t = name_time(fn)
        if not fn.endswith(".csv"):
            if fn.endswith(".part"): os.remove(p)
            continue
        if t is None or now - t > dt.timedelta(days=MAX_AGE_D): os.remove(p); continue
        kept.append((t, p))
    out = os.path.join(folder, "v_PC.csv")
    if not kept:
        if os.path.exists(out): os.remove(out)
        return 0, None
    with open(out + ".part", "w") as f:
        f.write(HEADER)
        for _, p in sorted(kept):
            f.write("".join(open(p).readlines()[2:]))
    os.replace(out + ".part", out)
    return len(kept), max(t for t, _ in kept)

def run(folder="in/pace", now=None, env=None, http=None, budget=BUDGET_S):
    """One run: never raises, prints one line, returns 0. -> also the list of granules read this run (probe)."""
    env = os.environ if env is None else env
    if env.get(SWITCH) != "1":
        print(f"pace: off ({SWITCH} is not 1)"); return 0
    now = now or dt.datetime.now(dt.timezone.utc)
    user, pw = env.get("EARTHDATA_USERNAME", ""), env.get("EARTHDATA_PASSWORD", "")
    secrets = [pw, user]; gdir = os.path.join(folder, "g"); os.makedirs(gdir, exist_ok=True)
    st = load_status(folder); seen = st.setdefault("seen", {}); bad = st.setdefault("bad", {})
    new, reason = [], None
    try:
        if not (user and pw): raise PaceError("no Earthdata login set")
        http = http or default_http(); clock = Clock(budget)
        token = get_token(user, pw, http, clock); secrets.append(token)
        todo = [e for e in search(now, http, clock) if e["name"] not in seen][:MAX_NEW]
        for e in todo:
            part = os.path.join(gdir, e["name"] + ".part")
            try:
                download(e["url"], part, token, http, clock)
                rows, info = grid_granule(part, now=now)
            except PaceError:
                bad[e["name"]] = bad.get(e["name"], 0) + 1
                if bad[e["name"]] >= 3: seen[e["name"]] = iso(now)   # a file NASA keeps serving broken is left alone after 3 tries
                raise
            finally:
                if os.path.exists(part): os.remove(part)
            write_csv(os.path.join(gdir, e["name"][:-3] + ".csv"), name_time(e["name"]), rows)
            seen[e["name"]] = iso(now); bad.pop(e["name"], None); new.append((e["name"], info))
        st["good"] = iso(now)
    except PaceError as e:
        reason = str(e)
    except (socket.timeout, TimeoutError):
        reason = "timed out"
    except urllib.error.URLError as e:
        reason = "timed out" if isinstance(e.reason, (socket.timeout, TimeoutError)) else f"NASA unreachable ({type(e.reason).__name__})"
    except (OSError, ValueError) as e:
        reason = f"{type(e).__name__}"
    except Exception as e:  # noqa: BLE001 - PACE never fails the build
        reason = f"unexpected {type(e).__name__}"
    cut = now - dt.timedelta(days=MAX_AGE_D + 1)
    st["seen"] = {k: v for k, v in seen.items() if (name_time(k) or now) > cut}
    st["bad"] = {k: v for k, v in bad.items() if (name_time(k) or now) > cut}
    if reason: reason = scrub(reason, secrets)[:200]; st["error"] = reason; st["tried"] = iso(now)   # (reasons are pace.py's own words; scrubbed anyway)
    else: st.pop("error", None)
    with open(os.path.join(folder, "status.json"), "w") as f: json.dump(st, f, indent=1)
    n, newest = prune_and_join(folder, now)
    old = f"; the newest is {(now - newest).total_seconds() / 3600:.0f} h old" if newest and now - newest > dt.timedelta(hours=STALE_H) else ""
    if not reason:
        line = (f"OK   pace: {len(new)} new granule{'' if len(new) == 1 else 's'}"
                + (" (" + ", ".join(f"{nm[9:24]} {i['clear_share'] * 100:.0f}% clear" for nm, i in new) + ")" if new else "")
                + f"; {n} kept{old}")
    elif n:
        line = f"KEEP pace: download failed ({reason}), using the last good copy from {st.get('good') or iso(newest)}{old}"
    else:
        line = f"FAIL pace: {reason}; no last good copy, so no PACE fill this run"
    print(line); run.new = new
    return 0

# ---------- the fill rule, and the probe's preview of it ----------
FILL_MAX_D = 7   # a PACE pass more than this many days older than the newest Sentinel-3 pass is not used (big_chl.py)
FILL_RULE = ("Each spot shows its newest clear look from any satellite; on the same day the morning Sentinel-3 look wins and PACE only "
             f"fills spots Sentinel-3 lost to cloud; a PACE pass more than {FILL_MAX_D} days old is not used.")
APP_JSON = "https://kylenelson-git.github.io/socal-fish-charts/data/app.json"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# the app's water color scale (web/app.js CHL_C) and its land color
CHL_STOPS = [(0, "#1b3a9b"), (.25, "#1a9cc6"), (.45, "#20b089"), (.65, "#9fcb3a"), (.82, "#d9b03a"), (1, "#93531f")]

def _unpack(s_, dtype):
    raw = base64.b64decode(s_[s_.index(":") + 1:])
    return np.frombuffer(raw, dtype)

def decode_app_chl(app):
    """The live app.json's water color, decoded exactly as web/app.js unpack() does ("c8": log10 = round((v/60 - 2) * 1000) / 1000,
    255 = no data; "i8": the index of the day each spot was seen, -1 = none). -> {L, age, days (dates), labels, range, built, pmBy}"""
    g, c = app["grid"], app["chl"]
    v = _unpack(c["now"], "u1").astype(float)
    L = np.where(v == 255, np.nan, np.round((v / 60 - 2) * 1000) / 1000).reshape(g["ny"], g["nx"])
    age = _unpack(c["age"], "i1").astype(int).reshape(g["ny"], g["nx"])
    built = dt.datetime.strptime(app["built"][:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
    days = []
    for lab in c["days"]:   # "Dec 10": the year is the build's, or the one before for a December day in a January build
        m_, d_ = lab.split(); y = built.year - (1 if MONTHS.index(m_) + 1 > built.month else 0)
        days.append(dt.date(y, MONTHS.index(m_) + 1, int(d_)))
    return {"L": L, "age": age, "days": days, "labels": list(c["days"]), "range": list(c["range"]), "built": built,
            "pmBy": c.get("pmBy"), "grid": g}

def points_to_grid(rows, maxd=0.0114):
    """PACE lattice points onto the app's 0.01-degree grid, each reaching maxd degrees (as big_chl.py's to_grid). -> log10"""
    from big_cfg import RES, NX, NY
    A = np.full((NY, NX), np.nan)
    if not rows: return A
    la = np.array([r[0] for r in rows]); lo = np.array([r[1] for r in rows]); v = np.log10(np.array([r[2] for r in rows]))
    I, J, DD, VV = [], [], [], []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            i = np.rint((la - LAT0) / RES).astype(int) + di; j = np.rint((lo - LON0) / RES).astype(int) + dj
            ok = (i >= 0) & (i < NY) & (j >= 0) & (j < NX)
            d = np.maximum(np.abs(LAT0 + i * RES - la), np.abs(LON0 + j * RES - lo)); ok &= d <= maxd
            I.append(i[ok]); J.append(j[ok]); DD.append(d[ok]); VV.append(v[ok])
    I, J, DD, VV = map(np.concatenate, (I, J, DD, VV)); o = np.argsort(-DD, kind="stable"); A[I[o], J[o]] = VV[o]
    return A

def fill_preview(A, P, t_pass, sea):
    """The fill rule on the live map A (decode_app_chl) and one PACE pass P (log10 on the app grid) seen at t_pass.
    PACE is shifted to the live map's level on spots both saw clear that same day (300 or more), else not shifted.
    -> (merged log10, source: 0 live map, 1 PACE, -1 none, info)"""
    L, age = A["L"], A["age"]; pday = (t_pass - dt.timedelta(hours=8)).date()
    seen = np.full(L.shape, None, object)
    for k, d in enumerate(A["days"]): seen[age == k] = d
    have = ~np.isnan(L) & sea; p = ~np.isnan(P) & sea
    newest_live = max(A["days"]) if A["days"] else None
    used = newest_live is None or (newest_live - pday).days <= FILL_MAX_D
    same = have & p & (seen == pday)
    shift = float(np.median((L - P)[same])) if same.sum() >= 300 else 0.0
    older = have & p & np.array([[s_ is not None and s_ < pday for s_ in row] for row in seen]) if used else np.zeros(L.shape, bool)
    gap = p & ~have if used else np.zeros(L.shape, bool)
    M = L.copy(); M[gap | older] = P[gap | older] + shift
    src = np.where(have, 0, -1); src[gap | older] = 1
    n = max(1, int(sea.sum()))
    info = {"used": bool(used and (gap | older).any()), "shift": round(shift, 3), "shift_cells": int(same.sum()), "pace_day": str(pday),
            "filled_pct": round(100 * gap.sum() / n, 1), "newer_pct": round(100 * older.sum() / n, 1), "kept_pct": round(100 * (have & ~older).sum() / n, 1),
            "live_pct": round(100 * have.sum() / n, 1), "after_pct": round(100 * (~np.isnan(M) & sea).sum() / n, 1)}
    return M, src, info

def lattice_json(rows, granule, t):
    """The PACE lattice as a small JSON: log10 chlorophyll packed like the app's ("c8", steps of 1/60 from -2, 255 = no data),
    row by row from the south-west corner (lat0, lon0), STEP degrees apart."""
    A = np.full((NI + 1, NJ + 1), 255, "u1")
    for la, lo, c in rows:
        A[int(round((la - LAT0) / STEP)), int(round((lo - LON0) / STEP))] = int(np.clip(np.rint((math.log10(c) + 2) * 60), 0, 254))
    return {"v": 1, "granule": granule, "pass_utc": iso(t), "lat0": LAT0, "lon0": LON0, "step": STEP, "ni": NI + 1, "nj": NJ + 1,
            "packing": "c8: log10 mg/m3 = byte / 60 - 2, 255 = no data, row-major from the south-west corner", "credit": CREDIT,
            "c8": base64.b64encode(A.tobytes()).decode()}

def lattice_from_json(J):
    A = np.frombuffer(base64.b64decode(J["c8"]), "u1").reshape(J["ni"], J["nj"]); out = []
    for i, j in zip(*np.nonzero(A != 255)):
        out.append((round(J["lat0"] + i * J["step"], 5), round(J["lon0"] + j * J["step"], 5), float(10 ** (A[i, j] / 60 - 2))))
    return out

def picture3(A, P, M, src, info, t_pass, clear_share, png, sea, built=None):
    """Three panels, the app's water color scale and box: the live map now, today's PACE pass alone, and the two together."""
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from big_cfg import RES
    cmap = LinearSegmentedColormap.from_list("chl", [(a, c) for a, c in CHL_STOPS]); cmap.set_bad((0, 0, 0, 0))
    lo, hi = A["range"]; now = built or dt.datetime.now(dt.timezone.utc)
    ext = (LON0 - RES / 2, LON0 + (A["L"].shape[1] - .5) * RES, LAT0 - RES / 2, LAT0 + (A["L"].shape[0] - .5) * RES)
    pst = (t_pass - dt.timedelta(hours=8))
    age_h = (now - A["built"]).total_seconds() / 3600
    newest = A["labels"][-1] if A["labels"] else "none"
    titles = [f"(a) The app now (built {age_h:.0f} h ago)", f"(b) PACE pass {pst.strftime('%b %d %I:%M %p').replace(' 0', ' ')} PST",
              "(c) The app with PACE switched on"]
    lines = [f"Newest clear look {newest}; {info['live_pct']:.0f}% of the water has a reading.",
             f"{clear_share * 100:.0f}% of the chart's cells clear of cloud on this pass.",
             f"PACE fills {info['filled_pct']:.0f}% more and updates {info['newer_pct']:.0f}% with a newer look; {info['after_pct']:.0f}% has a reading."]
    fig, axs = plt.subplots(3, 1, figsize=(6.4, 18), dpi=120)
    land = np.where(sea, np.nan, 1.0)
    for ax, F_, t_, l_ in zip(axs, [A["L"], np.where(sea, P, np.nan), M], titles, lines):
        ax.set_facecolor("#0b1622")
        ax.imshow(land, origin="lower", extent=ext, cmap=LinearSegmentedColormap.from_list("land", ["#5a5f66", "#5a5f66"]), interpolation="nearest")
        ax.imshow(np.where(sea, F_, np.nan), origin="lower", extent=ext, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
        if F_ is M:
            ax.contour(np.arange(M.shape[1]) * RES + LON0, np.arange(M.shape[0]) * RES + LAT0, (src == 1).astype(float), levels=[0.5], colors="white", linewidths=0.6)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_aspect(1 / math.cos(math.radians(32.4)))
        ax.set_title(t_, fontsize=12, color="#111111", loc="left", fontweight="bold"); ax.tick_params(labelsize=7)
        ax.text(0.0, -0.09, l_, transform=ax.transAxes, fontsize=9.5, color="#111111", va="top")
    import textwrap
    fig.text(0.08, 0.104, textwrap.fill("White outline in (c): the part PACE fills. " + FILL_RULE, 92), fontsize=8.5, color="#111111", va="top")
    cax = fig.add_axes([0.15, 0.052, 0.7, 0.010]); sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(lo, hi))
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal"); cb.set_ticks([lo, hi]); cb.set_ticklabels([f"{10 ** lo:.2f} clear", f"{10 ** hi:.1f} green"])
    cb.set_label("Water color, mg/m³ chlorophyll (the app's scale)", fontsize=9)
    fig.text(0.02, 0.004, textwrap.fill(CREDIT + "; app map: Copernicus Sentinel-3, NOAA-20/21 VIIRS, Aqua MODIS", 130), fontsize=6.5, color="#333333")
    fig.subplots_adjust(left=0.08, right=0.97, top=0.985, bottom=0.14, hspace=0.3)
    fig.savefig(png, facecolor="white"); plt.close(fig)

def _quiet_noaa(nm, outdir):
    """One request for one NOAA feed (fetch.py's first address only, no retries, printed nothing): the CSV path or None."""
    import contextlib, io as _io, fetch
    here = os.getcwd()
    try:
        os.chdir(outdir); os.makedirs("in", exist_ok=True); fetch.BUDGET = 40
        g = list({g_[0]: g_ for g_ in fetch.GRID}[nm]); g[5] = 3
        with contextlib.redirect_stdout(_io.StringIO()):
            ok = fetch.get(nm, [next(fetch.grid_urls(*g[1:]))], {})
        return os.path.join(outdir, "in", f"{nm}.csv") if ok else None
    except Exception:  # noqa: BLE001
        return None
    finally:
        os.chdir(here)

def compare_safe(folder, outdir, fetcher=None):
    """PACE against the same Pacific day's Sentinel-3 and VIIRS on lattice cells both saw clear. Never raises: when NOAA
    does not answer, {"NOAA": "NOAA did not answer"}."""
    fetcher = fetcher or (lambda nm: _quiet_noaa(nm, outdir)); res = {}
    try:
        P = _read_points(os.path.join(os.path.abspath(folder), "v_PC.csv"))
        for nm in ("m_S3A", "m_S3B", "v_N20", "v_N21"):
            path = fetcher(nm)
            if not path: continue
            O = _read_points(path); res.setdefault(nm, "no same-day spots")
            for d in sorted(set(P.date) & set(O.date)):
                a = P[P.date == d].groupby("k").c.apply(lambda s_: float(np.exp(np.log(s_).mean())))
                b = O[O.date == d].groupby("k").c.apply(lambda s_: float(np.exp(np.log(s_).mean())))
                both = a.index.intersection(b.index)
                if len(both) < 30: continue
                r = np.log10(a[both].values / b[both].values)
                res[f"{nm} {d}"] = {"cells": int(len(both)), "pace_over_other": round(float(10 ** np.median(r)), 3),
                                     "spread_factor": round(float(10 ** np.median(np.abs(r - np.median(r)))), 3)}
                res.pop(nm, None)
    except Exception as e:  # noqa: BLE001
        res["error"] = type(e).__name__
    return res or {"NOAA": "NOAA did not answer"}

def _read_points(path):
    import pandas as pd
    d = pd.read_csv(path, skiprows=[1]).rename(columns={"chlor_a": "c", "chlorophyll": "c"})
    if len(d) and d.longitude.max() > 180: d["longitude"] = d.longitude - 360
    d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); d = d[np.isfinite(d.c) & (d.c > 0)]
    d["date"] = (d.t - pd.Timedelta(hours=8)).dt.strftime("%Y-%m-%d")
    d["k"] = (np.rint((d.latitude - LAT0) / STEP).astype(int) * (NJ + 1) + np.rint((d.longitude - LON0) / STEP).astype(int))
    return d

# ---------- the probe (pace-probe.yml): proof against NASA's real data ----------
def probe(outdir):
    """Downloads the newest one or two granules into OUTDIR/in/pace, prints a short summary, and writes OUTDIR/summary.json,
    OUTDIR/pace_lattice.json (the newest clear pass, readable without NASA) and OUTDIR/pace.png (three panels: the live app's
    water color, the pass alone, the two together under the fill rule)."""
    outdir = os.path.abspath(outdir); os.makedirs(outdir, exist_ok=True); now = dt.datetime.now(dt.timezone.utc)
    folder = os.path.join(outdir, "in", "pace"); run.new = []
    run(folder, now=now, env={**os.environ, SWITCH: "1"}, budget=300)
    summary = {"product": SHORT_NAME, "credit": CREDIT, "fill_rule": FILL_RULE, "run_utc": iso(now), "granules": []}
    best = None
    for name, info in run.new:
        t = name_time(name); pst = t - dt.timedelta(hours=8)
        g = dict(info, file=name, pass_utc=iso(t), pass_pacific=pst.strftime("%a %b %d %I:%M %p PST"),
                 age_h=round((now - t).total_seconds() / 3600, 1))
        summary["granules"].append(g)
        if info["clear_cells"] and (best is None or info["clear_cells"] > best[1]["clear_cells"]): best = (name, info)
        print(f"PACE {name}: pass {g['pass_pacific']}, {g['age_h']} h old, swath {g['shape'][0]} x {g['shape'][1]} pixels, "
              f"{g['in_box']} in the chart box, {g['clear_cells']} of {g['cells']} lattice cells clear ({g['clear_share'] * 100:.0f}%), "
              f"chlorophyll min {g['min']} / median {g['median']} / max {g['max']} mg/m3")
    import gzip   # ONE-TIME, this branch only, never merged
    for name, info in run.new:
        rows = _read_points(os.path.join(folder, "g", name[:-3] + ".csv")); rows = [(r.latitude, r.longitude, r.c) for r in rows.itertuples()]
        print("LATTICE " + base64.b64encode(gzip.compress(json.dumps(lattice_json(rows, name, name_time(name))).encode())).decode())
    return
    for k, v in summary["compare"].items(): print(f"vs {k}: {v}")
    if best:
        try:
            name, info = best; t = name_time(name)
            rows = _read_points(os.path.join(folder, "g", name[:-3] + ".csv"))
            rows = [(r.latitude, r.longitude, r.c) for r in rows.itertuples()]
            json.dump(lattice_json(rows, name, t), open(os.path.join(outdir, "pace_lattice.json"), "w"))
            req = urllib.request.Request(APP_JSON, headers={"User-Agent": UA})
            app = json.loads(urllib.request.urlopen(req, timeout=60).read())
            if not app.get("chl"): raise PaceError("the live app has no water color in this build")
            A = decode_app_chl(app); sea = np.load("b_sea.npy"); P = points_to_grid(rows)
            M, src, fi = fill_preview(A, P, t, sea)
            picture3(A, P, M, src, fi, t, info["clear_share"], os.path.join(outdir, "pace.png"), sea, built=now)
            summary["preview"] = dict(fi, live_built=app["built"], live_newest=A["labels"][-1] if A["labels"] else None, pass_file=name)
            print(f"preview: live map built {app['built']} (newest clear look {summary['preview']['live_newest']}); with PACE: "
                  f"{fi['filled_pct']}% filled, {fi['newer_pct']}% newer, {fi['after_pct']}% of the water with a reading "
                  f"(was {fi['live_pct']}%); level shift {fi['shift']} on {fi['shift_cells']} same-day cells")
        except Exception as e:  # noqa: BLE001 - the picture is a bonus; the summary still goes out
            summary["preview_error"] = f"{type(e).__name__}: {str(e)[:200]}"; print(f"preview skipped: {summary['preview_error']}")
    else:
        print("preview skipped: no clear PACE pass this run")
    json.dump(summary, open(os.path.join(outdir, "summary.json"), "w"), indent=1)
    return summary

if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        probe(sys.argv[2] if len(sys.argv) > 2 else "pace-probe")
    else:
        run()
    sys.exit(0)
