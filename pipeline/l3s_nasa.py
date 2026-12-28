"""NASA's copy of NOAA's sharp temperature map, for when NOAA's server can't deliver it (Dec 22, 2026; the spec's "NASA's copy of the
sharp map: the requirement"). fetch.py calls stand_in() only after its own m_l3s download has failed, and only with SFC_L3S_NASA=1.

The data: GHRSST NOAA/STAR ACSPO L3S-LEO daily v2.81 (doi.org/10.5067/GHLDY-3S281), made by NOAA/STAR and kept by NASA's PO.DAAC. One
410 MB file a day for the whole world on a 0.02 degree grid, sea_surface_temperature in kelvin and quality_level 0 to 5. NASA's OPeNDAP
server cuts our box out of each file, so a day is well under 1 MB. NASA open data, free for commercial use; credit: CREDIT.
Written as the same CSV NOAA's ERDDAP gives (degree_C), so nothing after fetch.py knows the difference.

mur_nasa.py uses the same steps for the gap-free blend (Dec 24, 2026): `src` below is the module that says what the map is, this one unless given.

Each build in an outage asks NASA's catalog once (no login). Only when it lists a day newer than the copy in hand, or that copy is too
old to use, does it log in and ask for the days. The login comes from EARTHDATA_USERNAME and EARTHDATA_PASSWORD, is never written or
printed, and the token goes to NASA's hosts only (pace.py's rules and code).

    python3 l3s_nasa.py --probe DIR [NOAA.csv]    read-only: NASA's days beside a NOAA copy of the same days -> DIR/summary.json
Needs h5py besides numpy; ensure_h5py() installs it on a build that gets this far.
"""
import contextlib, datetime as dt, json, math, os, re, signal, subprocess, sys, tempfile, urllib.parse, urllib.request
import numpy as np
from big_cfg import LON0, LAT0, LON1, LAT1
import nasa_files, pace, polite; polite.install()   # NASA requests: our user agent with the contact, and counted (polite.py)

SWITCH = "SFC_L3S_NASA"
SHORT_NAME = "L3S_LEO_DY-STAR-v2.81"
CMR = "https://cmr.earthdata.nasa.gov/search/granules.umm_json"
CREDIT = "NOAA/STAR ACSPO via NASA PO.DAAC"
H5PY = "h5py==3.16.0"
DAYS, MIN_DAYS, BACK_D = 6, 3, 10    # as fetch.py asks NOAA: the newest 6 days, at least 3 of them
BUDGET_S, MIN_S = 120, 30            # seconds for all of it; not started with less than MIN_S left
FEED, HOUR = "m_l3s", "12"            # fetch.py's name for it, and the hour each day's map is stamped (UTC)
MAX_BYTES = 20_000_000               # a day's box is under 1 MB; more means the box was ignored
ENOUGH = 0                           # (mur_nasa.py: 5) a usable copy in hand gives way only to at least this many days
MAX_DAY_H = 84                       # NASA's newest day may be this old, as heads.py calls NOAA's old; past it our copy, then the blend, are more honest
LATE_H = 50                          # asked first (SFC_NASA_FIRST): past this age of NASA's newest day NOAA is asked too. A day is posted 28 to 35 hours after it begins, at 12:00 of it 12 hours less, and stays the newest for a day more (45 days checked, Dec 24, 2026: 3 came later)
STEP = 0.02
T_MIN, T_MAX = 5.0, 35.0             # degrees C, all but the coldest and warmest 1% of top-quality cells (the box holds a few lakes)
MED_MIN, MED_MAX = 9.0, 28.0         # and the day's median of them
HEADER = "time,latitude,longitude,sea_surface_temperature,quality_level\nUTC,degrees_north,degrees_east,degree_C,\n"
NAME = re.compile(r"(\d{8})120000-STAR-L3S_GHRSST-SSTsubskin-LEO_Daily-ACSPO_V2\.81-v02\.0-fv01\.0")
# the box, on the grid's cell centers (89.99 N going south, 179.99 W going east)
N_, S_, W_, E_ = LAT1 + 0.01, LAT0 - 0.01, LON0 - 0.01, LON1 + 0.01
I0, I1 = round((89.99 - N_) / STEP), round((89.99 - S_) / STEP)
J0, J1 = round((W_ + 179.99) / STEP), round((E_ + 179.99) / STEP)

class NasaError(Exception): pass
class Damaged(NasaError): pass    # the file didn't arrive whole: asked for again next build
class TimesUp(NasaError): pass
on = lambda env=None: (os.environ if env is None else env).get(SWITCH, "0") == "1"

@contextlib.contextmanager
def wall(seconds):
    """A hard end: a server that sends a byte a second never trips a socket timeout, and fetch.py is killed at its own limit."""
    def ring(*_): raise TimesUp("timed out (NASA's time in this build is used up)")
    old = signal.signal(signal.SIGALRM, ring); signal.setitimer(signal.ITIMER_REAL, max(1, seconds))
    try: yield
    finally: signal.setitimer(signal.ITIMER_REAL, 0); signal.signal(signal.SIGALRM, old)

listed = {}   # each map's last catalog answer in this build, so baja_nasa.py needn't ask again for the blend's
def catalog(now, http, clock, src):
    """The newest DAYS maps NASA lists: [{day, name, url, file, updated}], oldest first. url: the cutting service's; file: the archive's (nasa_files.py)."""
    listed.pop(src.SHORT_NAME, None)
    q = urllib.parse.urlencode({"short_name": src.SHORT_NAME, "temporal": f"{pace.iso(now - dt.timedelta(days=BACK_D))},", "sort_key": "-start_date", "page_size": 20})
    body = http(urllib.request.Request(f"{CMR}?{q}", headers={"User-Agent": polite.UA}), clock.left(30)).read(5_000_000)
    out = {}
    try:
        for it in json.loads(body)["items"]:
            u = it["umm"]; m = src.NAME.fullmatch(u["GranuleUR"])
            links = [r["URL"] for r in (u.get("RelatedUrls") if isinstance(u.get("RelatedUrls"), list) else []) if isinstance(r, dict) and isinstance(r.get("URL"), str)]   # (one without an address isn't ours, and spoils nothing)
            url = next((x for x in links if x.startswith("https://opendap.earthdata.nasa.gov/") and x.endswith(u["GranuleUR"])), None)
            whole = next((x for x in links if re.fullmatch(r"https://archive\.podaac\.earthdata\.nasa\.gov/\S+", x) and x.endswith("/" + u["GranuleUR"] + ".nc")), None)
            if not m or not (whole if nasa_files.on() else url): continue
            d = m.group(1); day = f"{d[:4]}-{d[4:6]}-{d[6:]}T{src.HOUR}:00:00Z"
            if day > pace.iso(now): continue
            out[day] = {"day": day, "name": u["GranuleUR"], "url": url, "file": whole, "updated": max(p["Date"] for p in u["ProviderDates"])}
    except (ValueError, KeyError, TypeError) as e:
        raise NasaError(f"NASA's catalog answered with something unreadable ({type(e).__name__})") from None
    listed[src.SHORT_NAME] = [out[d] for d in sorted(out)][-DAYS:]
    return listed[src.SHORT_NAME]

def box_url(url):
    b = f"[{I0}:1:{I1}][{J0}:1:{J1}]"
    ce = f"/time;/lat[{I0}:1:{I1}];/lon[{J0}:1:{J1}];/sea_surface_temperature[0:1:0]{b};/quality_level[0:1:0]{b}"
    return f"{url}.dap.nc4?dap4.ce=" + urllib.parse.quote(ce, safe="")

def parts():
    b = (slice(0, 1), (I0, I1, 1), (J0, J1, 1))
    return [("time", None), ("lat", (b[1],)), ("lon", (b[2],)), ("sea_surface_temperature", b), ("quality_level", b)]

capped = set()   # the maps whose files needed too many requests in this build: not tried again (Baja's are the blend's)
def get_box(src, d, dest, token, http, clock):
    """Day d's box: from NASA's cutting service, or (SFC_NASA_WAY=files) out of the file in its archive."""
    if not nasa_files.on(): pace.download(src.box_url(d["url"]), dest, token, http, clock, src.MAX_BYTES); return
    if src.SHORT_NAME in capped: raise NasaError(f"over {nasa_files.MOST_ASKS} requests for one file earlier in this build; not tried again")
    try: n = nasa_files.cut(d["file"], dest, src.parts(), token, http, clock, src.MAX_BYTES)
    except nasa_files.TooMany: capped.add(src.SHORT_NAME); raise
    except nasa_files.Changed as e: raise Damaged(str(e)) from None
    print(f"     {src.FEED} (NASA) {d['day'][:10]}: {n['requests']} pieces, {n['bytes'] / 1e6:.1f} MB")

def in_order(ny, nx, *sets):
    """Every (1 x) ny x nx, rows south to north or north to south first: the same count of cells the other way round isn't the same map."""
    return all(x.shape in ((ny, nx), (1, ny, nx)) for x in sets)

def _one(ds, k, default=None):
    v = ds.attrs.get(k, default)
    if isinstance(v, np.ndarray): v = v.reshape(-1)[0]
    return v.decode() if isinstance(v, bytes) else v

def read_day(path, day):
    """A day's box -> CSV lines, as NOAA's ERDDAP writes them. Anything not as the contract says is an error, never a guess."""
    import h5py
    try:
        with h5py.File(path, "r") as f:
            la, lo, t = (np.asarray(f[k][...], float).reshape(-1) for k in ("lat", "lon", "time"))
            s, q = f["sea_surface_temperature"], f["quality_level"]
            unit, scale, off, fill = str(_one(s, "units", "")).lower(), _one(s, "scale_factor"), _one(s, "add_offset"), _one(s, "_FillValue")
            tunit, raw, ql = str(_one(f["time"], "units", "")), np.asarray(s[...]), np.asarray(q[...]).astype(int)
    except TimesUp: raise
    except Exception as e:  # noqa: BLE001 - h5py raises OSError, KeyError, ValueError on a damaged or different file
        raise Damaged(f"unreadable file ({type(e).__name__})") from None
    if unit != "kelvin" or None in (scale, off, fill): raise NasaError(f"temperature isn't packed kelvin (units {unit!r})")
    if not np.issubdtype(raw.dtype, np.integer): raise NasaError("temperature isn't packed kelvin (already unpacked)")
    ny, nx = I1 - I0 + 1, J1 - J0 + 1
    if len(la) != ny or len(lo) != nx or not in_order(ny, nx, raw, ql): raise NasaError(f"wrong size {len(la)} x {len(lo)}")
    if np.abs(la - (N_ - STEP * np.arange(ny))).max() > 0.002 or np.abs(lo - (W_ + STEP * np.arange(nx))).max() > 0.002:
        raise NasaError(f"the grid isn't where it should be ({la[0]:.2f} to {la[-1]:.2f}, {lo[0]:.2f} to {lo[-1]:.2f})")
    if not tunit.startswith("seconds since 1981-01-01") or len(t) != 1: raise NasaError(f"unexpected time ({tunit!r})")
    if pace.iso(dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(seconds=t[0]))[:10] != day[:10]: raise NasaError("the file is for another day")
    raw, ql = raw.reshape(ny, nx), ql.reshape(ny, nx)
    c = np.where(raw == fill, np.nan, raw * float(scale) + float(off) - 273.15); top = c[(ql == 5) & np.isfinite(c)]
    if ql.max() > 5: raise NasaError(f"unknown quality level {ql.max()}")
    if top.size and not (T_MIN <= np.percentile(top, 1) and np.percentile(top, 99) <= T_MAX and MED_MIN <= np.median(top) <= MED_MAX):
        raise NasaError(f"temperatures out of range ({top.min():.1f} to {top.max():.1f} C)")
    lat, lon = [f"{N_ - STEP * i:.2f}" for i in range(ny)], [f"{W_ + STEP * j:.2f}" for j in range(nx)]
    return [f"{day},{lat[i]},{lon[j]},{'NaN' if math.isnan(c[i, j]) else format(c[i, j], '.2f')},{ql[i, j] if ql[i, j] >= 0 else 'NaN'}\n" for i in range(ny) for j in range(nx)]

def ensure_h5py(clock):
    try: import h5py  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", H5PY], check=True, timeout=clock.left(60), capture_output=True)

def why(e, *secrets):
    """An error in words fit for a public log: our own messages, else only its kind (another's text could hold a signed link)."""
    if isinstance(e, (NasaError, pace.PaceError)): return pace.scrub(str(e), secrets)[:300]
    return type(e).__name__ + (f" {e.code}" if isinstance(getattr(e, "code", None), int) else "") + (" (timed out)" if isinstance(e, TimeoutError) else "")

def days_csv(days, dest, token, http, clock, refused, need, src):
    """Downloads the days into `dest` (a CSV). -> the days that arrived, the last failure's words. A day refused for what is in it goes into `refused`
    ({day: updated}) and is left out. A refused login, no time left, a file that isn't our box or a third damaged one end it,
    and so does losing the last of the days worth coming for (`need`: newer than the copy in hand)."""
    got, lines, damaged, say = [], [], 0, ""
    with tempfile.TemporaryDirectory() as tmp:
        for d in reversed(days):   # newest first: a slow server costs the oldest day
            p = os.path.join(tmp, "d.nc4")
            try:
                get_box(src, d, p, token, http, clock)
                lines.append(src.read_day(p, d["day"])); got.append(d)
            except Exception as e:  # noqa: BLE001
                say = why(e, token); print(f"     {src.FEED} (NASA) {d['day'][:10]}: {say[:160]}")
                if any(x in say for x in ("login refused", "timed out", "file over", "requests for one file")): break
                if isinstance(e, Damaged): damaged += 1
                elif isinstance(e, NasaError): refused[d["day"]] = d["updated"]
                need = need - {d["day"]}
                if damaged >= 3 or not need: break
    with open(dest, "w") as f: f.write(src.HEADER + "".join("".join(x) for x in reversed(lines)))
    return got[::-1], say

def too_old(day, now, limit=MAX_DAY_H): return (now - dt.datetime.fromisoformat(day.replace("Z", "+00:00"))).total_seconds() / 3600 > limit

def stand_in(dest, ours_last, ours_usable, refused, now=None, env=None, http=None, budget=BUDGET_S, src=None, ours_n=None):
    """-> True when `dest` holds NASA's days, False when NASA has no day newer than the usable copy in hand. Raises on failure.
    One rule: NASA's map is taken only for a newer day (or when ours can't be used). A day NASA corrects later comes with the next
    newer day, when all six are fetched again. `refused`: {day: updated} of the days refused for their content, kept up to date here
    whatever the outcome: such a day is asked for again only when NASA posts it again. `ours_n`: how many days NASA's copy in hand holds;
    one with fewer than src.ENOUGH is asked for again, whole, once NASA lists that many, and gives way to as many days as it has."""
    src = src or sys.modules[__name__]; enough = min(src.ENOUGH, ours_n or src.ENOUGH); env = os.environ if env is None else env; now = now or dt.datetime.now(dt.timezone.utc)
    user, pw = env.get("EARTHDATA_USERNAME", ""), env.get("EARTHDATA_PASSWORD", "")
    try:
        with wall(min(budget, BUDGET_S)):
            if budget < MIN_S: raise NasaError("no time left this build")
            if not (user and pw): raise NasaError("no Earthdata login set")
            http, clock = http or pace.default_http(), pace.Clock(min(budget, BUDGET_S))
            listed = catalog(now, http, clock, src)
            if len(listed) < MIN_DAYS: raise NasaError(f"NASA lists only {len(listed)} days")   # an empty answer, or renamed files: not "nothing newer"
            days = [d for d in listed if refused.get(d["day"]) != d["updated"]]
            for k in set(refused) - {d["day"] for d in listed}: del refused[k]
            need = {d["day"] for d in days if not ours_usable or d["day"] > ours_last}
            if ours_usable and ours_n is not None and ours_n < src.ENOUGH <= len(days) and days[-1]["day"] >= ours_last: need = {d["day"] for d in days}
            if ours_usable and not need: return False
            if len(days) < (max(MIN_DAYS, enough) if ours_usable else MIN_DAYS): raise NasaError(f"NASA lists only {len(days)} days we can use")
            if too_old(days[-1]["day"], now, src.MAX_DAY_H): raise NasaError(f"NASA's newest day ({days[-1]['day'][:10]}) is over {src.MAX_DAY_H} hours old too")
            ensure_h5py(clock)
            got, say = days_csv(days, dest, pace.get_token(user, pw, http, clock), http, clock, refused, need, src)
            if ours_usable and not need & {d["day"] for d in got}:
                if all(refused.get(d["day"]) == d["updated"] for d in days if d["day"] in need): return False   # remembered, so not asked for again
                raise NasaError(f"none of the new days arrived ({say})")
            if ours_usable and len(got) < enough: raise NasaError(f"only {len(got)} of {len(days)} days arrived ({say}), so the copy in hand stays")
            if ours_usable and ours_n is not None and got[-1]["day"] < ours_last: raise NasaError(f"the newest day in hand ({ours_last[:10]}) didn't arrive again ({say}), so the copy in hand stays")
            if len(got) < MIN_DAYS: raise NasaError(f"only {len(got)} days arrived")
            if too_old(got[-1]["day"], now, src.MAX_DAY_H): raise NasaError(f"the newest day that arrived ({got[-1]['day'][:10]}) is over {src.MAX_DAY_H} hours old")
            return True
    except Exception as e:  # noqa: BLE001
        raise NasaError(why(e, user, pw)) from None

def compare(nasa_csv, noaa_csv):
    """The proof the requirement asks for: the two copies of the same days, cell by cell."""
    import pandas as pd
    a, b = (pd.read_csv(p, skiprows=[1]) for p in (nasa_csv, noaa_csv))
    for x in (a, b): x["i"] = np.rint(x.latitude * 100).astype(int); x["j"] = np.rint(x.longitude * 100).astype(int)
    out = {"days": {}, "nasa_days": sorted(a.time.unique()), "noaa_days": sorted(b.time.unique())}
    for t in sorted(set(a.time) & set(b.time)):
        m = a[a.time == t].merge(b[b.time == t], on=["i", "j"]); qa, qb = m.quality_level_x == 5, m.quality_level_y == 5; both = m[qa & qb]
        diff = (both.sea_surface_temperature_x - both.sea_surface_temperature_y).abs()
        out["days"][t[:10]] = {"cells": int((a.time == t).sum()), "same_place": len(m), "top_nasa": int(qa.sum()), "top_noaa": int(qb.sum()), "top_both": len(both),
                               "nasa_top_C": [round(float(x), 2) for x in m[qa].sea_surface_temperature_x.quantile([0, .01, .5, .99, 1])] if qa.any() else None,
                               "within_0.05C": round(float((diff <= 0.05).mean()), 4) if len(both) else None, "worst_C": round(float(diff.max()), 3) if len(both) else None}
    ok = [d for d in out["days"].values() if max(d["top_nasa"], d["top_noaa"]) >= 500]   # (a day all cloud in both says nothing)
    out["pass"] = len(ok) >= 2 and all((d["within_0.05C"] or 0) >= 0.99 and d["same_place"] == d["cells"] and d["top_both"] >= 0.99 * max(d["top_nasa"], d["top_noaa"]) for d in ok)
    return out

def probe(outdir, noaa=None):
    os.makedirs(outdir, exist_ok=True); csv = os.path.join(outdir, "m_l3s_nasa.csv"); s = {"checked": pace.iso(dt.datetime.now(dt.timezone.utc))}
    try:
        stand_in(csv, None, False, {})
        try: nasa_copy = json.load(open(os.path.join(os.path.dirname(noaa or ""), "status.json")))["m_l3s"].get("via")
        except (OSError, ValueError, KeyError): nasa_copy = None
        if nasa_copy: s["pass"] = False; s["note"] = "the copy in hand is NASA's own: nothing to compare with"
        elif noaa and os.path.exists(noaa): s.update(compare(csv, noaa))
        else: s["pass"] = False; s["note"] = "no NOAA copy to compare with"
    except Exception as e: s["error"] = why(e); s["pass"] = False  # noqa: BLE001
    json.dump(s, open(os.path.join(outdir, "summary.json"), "w"), indent=1); print(json.dumps(s, indent=1)); return s

if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    sys.exit(0 if probe(sys.argv[2], *sys.argv[3:4]).get("pass") else 1)
