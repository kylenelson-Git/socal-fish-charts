"""(As the only source, ndbc_all.py's files with every buoy at once come first, and the station files below stand in for them.)
Buoy readings straight from NOAA NDBC: the only source with SFC_NDBC_ONLY=1 (daily.yml's default, Dec 24, 2026; polite.py says
why), else used when NOAA's ERDDAP servers refuse the GitHub runner (they block some shared cloud IP addresses). Station positions and names come from NDBC's activestations.xml;
readings from each station's realtime2 file (last 45 days) or 5day2 file (last 5 days).

Returns CSV text in the same layout as ERDDAP's cwwcNDBCMet table (header row, units row, then data), so the
callers read it exactly as they read ERDDAP.
"""
import datetime as dt, io, math, threading, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
UNITS = {"station": "", "station_name": "", "longitude": "degrees_east", "latitude": "degrees_north", "time": "UTC", "WD": "degrees_true",
         "WSPD": "m s-1", "GST": "m s-1", "WVHT": "m", "DPD": "s", "MWD": "degrees_true", "ATMP": "degree_C", "WTMP": "degree_C"}
RENAME = {"WDIR": "WD"}


def _get(url, timeout=90):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read().decode("latin-1")


RETRY_S, AGAIN_S = 3, 30   # the only source gets one more try after RETRY_S, of at most AGAIN_S; not for a file that isn't there
def by(end, fn):
    """fn(), or an error at `end` (monotonic). A socket's timeout is for each wait, so a server sending a byte at a time could hold a
    download for minutes: the thread it runs in is left behind then, as in _within."""
    out = []
    def work():
        try: out.append((fn(), None))
        except Exception as e: out.append((None, e))  # noqa: BLE001
    t = threading.Thread(target=work, daemon=True); t.start()
    while t.is_alive() and time.monotonic() < end: time.sleep(0.02)
    if not out: raise TimeoutError("out of time")
    if out[0][1]: raise out[0][1]
    return out[0][0]


def _get_again(url, timeout, end=None):   # end: the time (monotonic) both tries must be done by
    try: return _get(url, timeout)
    except Exception as e:  # noqa: BLE001
        if not polite.ndbc_only() or (isinstance(e, urllib.error.HTTPError) and e.code == 404): raise
        left = AGAIN_S if end is None else min(AGAIN_S, end - time.monotonic() - RETRY_S)
        if left < 1: raise
        time.sleep(RETRY_S); return _get(url, min(timeout, left))


def stations(lon0, lon1, lat0, lat1, timeout=90, end=None):
    root = ET.fromstring(_get_again("https://www.ndbc.noaa.gov/activestations.xml", timeout, end))
    out = []
    for s in root.iter("station"):
        try: la, lo = float(s.get("lat")), float(s.get("lon"))
        except (TypeError, ValueError): continue
        if lat0 <= la <= lat1 and lon0 <= lo <= lon1 and s.get("type") in ("buoy", "fixed"):
            out.append((s.get("id").upper(), s.get("name") or s.get("id"), la, lo))
    return out


class NoFile(list): pass   # a station with no standard met file (404)
class Gap(list):
    """No rows because the request failed (unlike a station with no file, a 404): why."""
    def __init__(s, why): super().__init__(); s.why = why


class Outage(RuntimeError): pass
MISS_MAX = 1 / 3   # as the only source, a table with more of the box's stations that have a file failed than this is an outage, not a table: the caller keeps its last good copy


def _series(sid, days, timeout=90):
    url = f"https://www.ndbc.noaa.gov/data/{'5day2/' + sid + '_5day' if days <= 4 else 'realtime2/' + sid}.txt"
    try: lines = _get_again(url, timeout).splitlines()
    except Exception as e:  # noqa: BLE001
        return NoFile() if isinstance(e, urllib.error.HTTPError) and e.code == 404 else Gap(e)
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


WORKERS, FILE_S = 6, 90   # main's pace: 6 files at a time, 90 s each


def _within(st, days, deadline):
    """main's pace (WORKERS at a time, FILE_S each) with an overall deadline (Dec 13, 2026). No file starts after the deadline, a
    file's timeout is cut to the time left when it starts, and this returns at the deadline with the stations read by then.
    The workers are daemon threads: one still waiting on NDBC at the deadline is left behind and cannot keep its script alive.
    (Waits by polling with sleep, not timed waits: the test gate's faked clock never ends a timed wait.)"""
    out, todo, lock = [None] * len(st), list(range(len(st))), threading.Lock()
    def work():
        while True:
            with lock:
                if not todo: return
                left = deadline - time.monotonic()
                if left <= 0: return
                k = todo.pop(0)
            out[k] = _series(st[k][0], days, max(1.0, min(FILE_S, left)))
    threads = [threading.Thread(target=work, daemon=True) for _ in range(min(WORKERS, len(st)))]
    for t in threads: t.start()
    while any(t.is_alive() for t in threads) and time.monotonic() < deadline: time.sleep(0.05)
    late = sum(1 for x in out if x is None)
    if late: print(f"NDBC direct: {late} of {len(st)} stations not read within the time limit")
    return [Gap("not read in time") if x is None else x for x in out]


def series(st, days, deadline):
    """Each station's own file, by the deadline. As the only source, too many failures raise (MISS_MAX)."""
    out = _within(st, days, deadline)
    gaps = [(s[0], x.why) for s, x in zip(st, out) if isinstance(x, Gap)]; have = sum(not isinstance(x, NoFile) for x in out)
    if gaps: print(f"NDBC direct: {len(gaps)} of {len(st)} stations failed ({gaps[0][0]}: {gaps[0][1]}): {', '.join(g[0] for g in gaps)}")
    if polite.ndbc_only() and len(gaps) > MISS_MAX * have: raise Outage(f"{len(gaps)} of {have} stations failed ({gaps[0][0]}: {gaps[0][1]})")
    return out


def table(cols, lon0, lon1, lat0, lat1, days, limit=None):
    """CSV text with ERDDAP's columns `cols` (a subset of UNITS) for every NDBC station in the box. limit (seconds, Dec 13,
    2026): the whole table returns within it, with the stations read by then (the callers set it to end just before their own
    hard time limit); None: main's code, no limit."""
    if limit is None:
        st = stations(lon0, lon1, lat0, lat1)
        with ThreadPoolExecutor(6) as ex:
            series_ = list(ex.map(lambda s: _series(s[0], days), st))
    else:
        deadline = time.monotonic() + limit; done = None
        if polite.ndbc_only():   # every buoy at once, 3 files or so (ndbc_all.py); failing that, a file a station
            import ndbc_all
            try: done = ndbc_all.table_rows(lon0, lon1, lat0, lat1, days, time.monotonic() + limit * (.45 if days <= 1 else .75))
            except Outage: raise   # the station files were read already
            except Exception as e:  # noqa: BLE001
                print(f"NDBC: the files with every buoy failed ({e}); reading the station files")
        if done: st, series_ = done
        else:
            left = deadline - time.monotonic()
            known = ndbc_all.load()["list"] if polite.ndbc_only() else None
            if known and 0 <= time.time() - known["at"] < ndbc_all.LIST_MAX_S:   # (it has just tried for a newer one)
                st = [tuple(x) for x in known["st"] if lat0 <= x[2] <= lat1 and lon0 <= x[3] <= lon1]
            elif not polite.ndbc_only(): st = stations(lon0, lon1, lat0, lat1, max(1.0, min(FILE_S, left)), deadline)
            else: st = by(deadline, lambda: stations(lon0, lon1, lat0, lat1, max(1.0, min(FILE_S, max(left - RETRY_S - AGAIN_S, left / 2))), deadline))
            series_ = series(st, days, deadline)
    buf = io.StringIO(); buf.write(",".join(cols) + "\n" + ",".join(UNITS[c] for c in cols) + "\n"); n = 0
    for (sid, name, la, lo), rows in zip(st, series_):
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
