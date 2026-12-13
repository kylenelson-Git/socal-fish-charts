"""Buoy readings straight from NOAA NDBC, used when NOAA's ERDDAP servers refuse the GitHub runner
(they block some shared cloud IP addresses). Station positions and names come from NDBC's activestations.xml;
readings from each station's realtime2 file (last 45 days) or 5day2 file (last 5 days).

Returns CSV text in the same layout as ERDDAP's cwwcNDBCMet table (header row, units row, then data), so the
callers read it exactly as they read ERDDAP.
"""
import datetime as dt, io, math, time, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, wait

import polite; polite.install()   # our user agent with the contact, and every NOAA request counted (Dec 13, 2026)
UA = {"User-Agent": polite.UA}
WORKERS, TIMEOUT_S = 2, 30   # 2 at a time, 30 s each (was 6 and 90 s); the callers give the whole table a time limit (second review)
UNITS = {"station": "", "station_name": "", "longitude": "degrees_east", "latitude": "degrees_north", "time": "UTC", "WD": "degrees_true",
         "WSPD": "m s-1", "GST": "m s-1", "WVHT": "m", "DPD": "s", "MWD": "degrees_true", "ATMP": "degree_C", "WTMP": "degree_C"}
RENAME = {"WDIR": "WD"}


def _get(url, timeout=TIMEOUT_S):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("latin-1")


def stations(lon0, lon1, lat0, lat1):
    root = ET.fromstring(_get("https://www.ndbc.noaa.gov/activestations.xml"))
    out = []
    for s in root.iter("station"):
        try: la, lo = float(s.get("lat")), float(s.get("lon"))
        except (TypeError, ValueError): continue
        if lat0 <= la <= lat1 and lon0 <= lo <= lon1 and s.get("type") in ("buoy", "fixed"):
            out.append((s.get("id").upper(), s.get("name") or s.get("id"), la, lo))
    return out


def _series(sid, days):
    url = f"https://www.ndbc.noaa.gov/data/{'5day2/' + sid + '_5day' if days <= 4 else 'realtime2/' + sid}.txt"
    try: lines = _get(url, TIMEOUT_S).splitlines()
    except Exception:  # noqa: BLE001  (no standard met file for this station)
        return []
    if len(lines) < 3: return []
    hdr = lines[0].lstrip("#").split()
    cut = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    rows = []
    for ln in lines[2:]:
        p = ln.split()
        if len(p) < len(hdr): continue
        r = dict(zip(hdr, p))
        try: t = dt.datetime(int(r["YY"]), int(r["MM"]), int(r["DD"]), int(r["hh"]), int(r["mm"]), tzinfo=dt.timezone.utc)
        except (KeyError, ValueError): continue
        if t < cut: continue
        rows.append((t, {RENAME.get(k, k): (None if v == "MM" else v) for k, v in r.items()}))
    return rows


def table(cols, lon0, lon1, lat0, lat1, days, budget=None):
    """CSV text with ERDDAP's columns `cols` (a subset of UNITS) for every NDBC station in the box. budget: seconds for the whole
    table; stations not read by then are left out, so the fallback can never run its caller past the caller's own time limit."""
    t_end = time.monotonic() + budget if budget else None
    st = stations(lon0, lon1, lat0, lat1)
    ex = ThreadPoolExecutor(WORKERS)
    futs = [ex.submit(_series, s[0], days) for s in st]
    done, late = wait(futs, timeout=None if t_end is None else max(0.0, t_end - time.monotonic()))
    for f in late: f.cancel()
    ex.shutdown(wait=False, cancel_futures=True)
    series = [f.result() if f in done and not f.exception() else [] for f in futs]
    if late: print(f"NDBC direct: {len(late)} of {len(st)} stations not read within its {budget:.0f} s")
    buf = io.StringIO(); buf.write(",".join(cols) + "\n" + ",".join(UNITS[c] for c in cols) + "\n"); n = 0
    for (sid, name, la, lo), rows in zip(st, series):
        for t, r in sorted(rows, key=lambda x: x[0]):
            v = {"station": sid, "station_name": '"' + name.replace('"', "'") + '"', "longitude": f"{lo:.3f}", "latitude": f"{la:.3f}",
                 "time": t.strftime("%Y-%m-%dT%H:%M:%SZ")}
            vals = []
            for c in cols:
                x = v.get(c, r.get(c))
                if c not in v:
                    try: x = "NaN" if x is None or math.isnan(float(x)) else x
                    except ValueError: x = "NaN"
                vals.append(x)
            buf.write(",".join(vals) + "\n"); n += 1
    print(f"NDBC direct: {len(st)} stations in the box, {n} readings over {days} day(s)")
    return buf.getvalue()


if __name__ == "__main__":
    print(table(["station", "station_name", "longitude", "latitude", "time", "WD", "WSPD", "GST", "WVHT", "DPD", "MWD", "ATMP", "WTMP"],
                -119.7, -116.9, 32.2, 33.8, 0.25)[:1500])
