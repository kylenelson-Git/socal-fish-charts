"""Polite requests to NOAA's servers (Dec 13, 2026). Kyle: "Make sure we are pulling data correctly from noaa. Don't want to bug
them if we don't have to." The whole contract is in README.md, "NOAA requests: the contract".

  - Who we are: every request says UA (the app, its public address and support@saltwaterdashboard.com) and accepts gzip.
  - Ask only when there can be something new: each satellite feed has a minimum time between downloads (FEEDS[name]["every"],
    under the hourly build's 45-minute gate, so a scheduled build always asks and only a rerun inside the same hour is held) and,
    for once-a-day products, one "anything new?" look per host per build (ERDDAP's allDatasets table: every dataset's newest time
    in one small request). A feed is downloaded only when the server has a newer time than our copy, or our copy is older than
    FEEDS[name]["refresh"] minutes (a safety net for a product NOAA re-posts under the same date).
  - Back off from a refusing host: a host that answered a build only with refusals or server faults (403, 429, 5xx) and gave no
    good answer at all rests BACKOFF_MIN[n-1] minutes after its n-th such build in a row (20, 40, then 60 min at most), then
    is tried again by itself; any good answer resets it. A timeout, a 404, no connection or an unreadable answer never starts a
    rest: at most it skips the host for the rest of that one run (run_skip). Every feed falls back to its own last good copy meanwhile, exactly as before.
  - Count: one line per request goes to LOG; `python3 polite.py --end` prints one line per build with the count per host, the
    first error each failing host gave, and updates the backoff (in/polite.json, carried between runs with the rest of in/).
Nothing here can fail a build: any trouble with the state file means "ask, as before".
"""
import contextlib, datetime as dt, gzip, io, json, os, sys, threading, time, urllib.error, urllib.parse, urllib.request, zlib
from collections import Counter

UA = "SaltwaterDashboard/1.0 (+https://kylenelson-git.github.io/socal-fish-charts; support@saltwaterdashboard.com)"
STATE = os.environ.get("SFC_POLITE_STATE", "in/polite.json")
LOG = os.environ.get("SFC_REQ_LOG", "/tmp/sfc-requests.log")
DEAD_FILE = os.environ.get("SFC_DEAD_FILE", "/tmp/sfc-dead-hosts.txt")
SEEDED = DEAD_FILE + ".backoff"          # hosts skipped this run only because they are backing off (not tried, so not counted)
NEWEST_CACHE = os.environ.get("SFC_NEWEST_CACHE", "/tmp/sfc-newest-{host}.json")
BACKOFF_MIN = (20, 40, 60)   # never longer than 60 min: the buoys, radar and GOES update hourly, so a rest costs one hourly build at most

CW, PFEG, UPWELL = "coastwatch.noaa.gov", "coastwatch.pfeg.noaa.gov", "upwell.pfeg.noaa.gov"
ERDDAP_HOSTS = (CW, PFEG, UPWELL)
refusal = lambda code: code in (403, 429) or (isinstance(code, int) and 500 <= code <= 599)   # the only answers that can start a rest
# fetch.py's feeds. every: minutes between downloads at least; refresh: minutes after which our copy is downloaded again even when
# the server shows nothing newer (None: no "anything new?" look, the feed is downloaded every `every` minutes). 6 h for every daily
# map: NOAA can re-post a day under the same time with more passes, and allDatasets gives only the newest time, so a re-posted day
# reaches the app within 6 hours. 12 h for MUR, a blend made once a day.
# Publishing cadence, from each dataset's ERDDAP metadata (time_coverage_resolution / its own summary), is in README's table.
FEEDS = {
    "m_l3s":    {"ds": "noaacwLEOACSPOSSTL3SnrtCDaily",   "hosts": [CW],           "every": 40, "refresh": 360},
    "m_mur":    {"ds": "jplMURSST41",                     "hosts": [PFEG, UPWELL], "every": 40, "refresh": 720},
    "m_S3A":    {"ds": "noaacwS3AOLCIchlaSectorDIDaily",  "hosts": [CW],           "every": 40, "refresh": 360},
    "m_S3B":    {"ds": "noaacwS3BOLCIchlaSectorDIDaily",  "hosts": [CW],           "every": 40, "refresh": 360},
    "olci_S3A": {"ds": "noaacwS3AOLCIchlaSectorDIDaily",  "hosts": [CW],           "every": 40, "refresh": 360},
    "olci_S3B": {"ds": "noaacwS3BOLCIchlaSectorDIDaily",  "hosts": [CW],           "every": 40, "refresh": 360},
    "v_N20":    {"ds": "noaacwN20VIIRSchlaSectorUSDaily", "hosts": [CW],           "every": 40, "refresh": 360},
    "v_N21":    {"ds": "noaacwN21VIIRSchlaSectorUSDaily", "hosts": [CW],           "every": 40, "refresh": 360},
    "v_AQ":     {"ds": "erdMWchla1day",                   "hosts": [PFEG, UPWELL], "every": 40, "refresh": 360},
    "m_buoy":   {"ds": "cwwcNDBCMet",                     "hosts": [PFEG, UPWELL], "every": 40, "refresh": None},
}
# Requests per host, counted (tools/test_polite_fetch.py sections 7 and 18): every script of the hourly build, from the one real
# local build of Dec 13, 2026 (tools/fixtures/noaa/build-requests-2026-12-13T0824Z.log) and simulations of fetch.py, goes.py and
# forecast_currents.py's record. BUDGET_BUILD: the most one healthy build may ask, a cold cache included (a first build reads
# forecast_currents.py's 48 days of radar: 24 extra coastwatch.pfeg requests). BUDGET_DAY: a day of warm builds (24 hourly and 4
# reruns), so it is NOT BUDGET_BUILD x 28. Counted Dec 13: a cold build cw 8, pfeg 45, upwell 2, NDFD 35, NDBC THREDDS 8, CO-OPS
# OPeNDAP 72, NHC 1; a day cw 63, pfeg 376, upwell 56, NDFD 980, NDBC THREDDS 224, CO-OPS 2016, NHC 28. Budgets: those plus ~10%.
NDFD, NDBC_DODS, COOPS, NHC = "digital.weather.gov", "dods.ndbc.noaa.gov", "opendap.co-ops.nos.noaa.gov", "www.nhc.noaa.gov"
BUDGET_BUILD = {CW: 9, PFEG: 50, UPWELL: 3, NDFD: 39, NDBC_DODS: 9, COOPS: 80, NHC: 2}
BUDGET_DAY = {CW: 70, PFEG: 415, UPWELL: 62, NDFD: 1080, NDBC_DODS: 247, COOPS: 2220, NHC: 31}

now_utc = lambda: dt.datetime.now(dt.timezone.utc)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
def parse(s):
    try: return dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError): return None
mins = lambda a, b: (a - b).total_seconds() / 60


# ---------- the state carried between runs ----------
def load(path=None):
    try:
        s = json.load(open(path or STATE))
        if isinstance(s, dict): return {"feeds": dict(s.get("feeds") or {}), "hosts": dict(s.get("hosts") or {})}
    except (OSError, ValueError, TypeError, AttributeError): pass
    return {"feeds": {}, "hosts": {}}

def save(state, path=None):
    try:
        os.makedirs(os.path.dirname(path or STATE) or ".", exist_ok=True)
        json.dump(state, open(path or STATE, "w"), indent=1)
    except OSError: pass


# ---------- ask only when there can be something new ----------
def due(state, name, now=None, newest=None):
    """(True, "") when feed `name` should be downloaded this build; (False, why) when its copy stands. `newest`: the server's newest
    time for the dataset ("2026-12-11T12:00:00Z"), or None when unknown (then only the minimum gap applies)."""
    now = now or now_utc(); f = FEEDS.get(name); st = state["feeds"].get(name) or {}
    asked = parse(st.get("asked"))
    if not f or asked is None or asked > now: return True, ""
    age = mins(now, asked)
    if age < f["every"]: return False, f"downloaded {age:.0f} min ago (at most every {f['every']} min)"
    if f["refresh"] and newest and st.get("last") and str(newest) <= str(st["last"]) and age < f["refresh"]:
        return False, f"nothing new on the server (newest {newest}, ours {st['last']}); downloaded {age:.0f} min ago"
    return True, ""

def mark(state, name, last, now=None):
    state["feeds"][name] = {"asked": iso(now or now_utc()), "last": last}


# ---------- back off from a failing host ----------
def backing_off(state, now=None):
    now = now or now_utc()
    return {h for h, v in state["hosts"].items() if (parse(v.get("until")) or now) > now}

def seed_dead(state, now=None):
    """Writes the hosts that are backing off into this run's dead-host file (fetch.py, currents.py, now.py and goes.py skip them)."""
    hs = sorted(backing_off(state, now))
    try:
        with open(DEAD_FILE, "a") as f: f.writelines(h + "\n" for h in hs)
        with open(SEEDED, "w") as f: f.writelines(h + "\n" for h in hs)
    except OSError: pass
    for h in hs:
        v = state["hosts"][h]
        print(f"{h}: resting after {v.get('fails')} failed build(s) in a row, until {v.get('until')} (first error: {v.get('first_error')})")
    return hs

def record(state, failed, answered, first_errors, now=None):
    """After a build: each host in `failed` (tried and refused, erred or stalled) waits longer; each host that answered and didn't
    fail is reset. Hosts that weren't tried stay as they were."""
    now = now or now_utc()
    for h in set(failed) - set(answered):
        v = state["hosts"].get(h) or {}
        n = int(v.get("fails", 0)) + 1
        state["hosts"][h] = {"fails": n, "since": v.get("since") or iso(now),
                             "until": iso(now + dt.timedelta(minutes=BACKOFF_MIN[min(n, len(BACKOFF_MIN)) - 1])),
                             "first_error": v.get("first_error") or first_errors.get(h) or "unknown"}
    for h in answered: state["hosts"].pop(h, None)


# ---------- count every request ----------
def note(host, ok, err="", refused=False):
    """One line per request: ok, refused (403, 429, 5xx: the only answers that can start a rest) or fail (anything else)."""
    try:
        with open(LOG, "a") as f: f.write(f"{host}\t{'ok' if ok else 'refused' if refused else 'fail'}\t{str(err).replace(chr(10), ' ').replace(chr(9), ' ')[:200]}"
                                          f"\t{os.path.basename(sys.argv[0] or '?')}\n")
    except OSError: pass

def run_skip(host, exc, write=True):
    """This run only: should the later requests and scripts skip `host` after `exc`? Yes for a refusal (403, 429, 5xx) from an
    ERDDAP host, and for no connection or no answer in time (a stall costs every later request its whole timeout). No for a 404 or
    a 400 (about one query), an unreadable answer, and any HTTP answer from the other hosts (the Weather Service and the CO-OPS
    model server: the scripts' own retries decide). Writes DEAD_FILE when yes. Never carried to the next build."""
    code = getattr(exc, "code", None)
    if isinstance(code, int): yes = refusal(code) and host in ERDDAP_HOSTS
    else: yes = isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError))
    if yes and write:
        try:
            with open(DEAD_FILE, "a") as f: f.write(host + "\n")
        except OSError: pass
    return yes

def read_log(script=False):
    """[host, ok|refused|fail, error] per request (with script=True, the script's file name as a fourth field)."""
    try: rows = [l.rstrip("\n").split("\t") for l in open(LOG) if l.strip()]
    except OSError: rows = []
    n = 4 if script else 3
    return [(r + [""] * (n - len(r)))[:n] for r in rows]

def per_script():
    """{script: Counter({host: requests})} for this run's log: how many requests each script made to each host."""
    out = {}
    for h, ok, err, sc in read_log(script=True): out.setdefault(sc or "?", Counter())[h] += 1
    return out

def first_error(host):
    """The first error `host` gave this run (from LOG), or "" (fetch.py names it when it skips the host for the rest of the run)."""
    return next((e for h, ok, e in read_log() if h == host and ok != "ok"), "")

def summary(rows=None):
    whole_log = rows is None; rows = read_log() if whole_log else rows
    n, bad, first = Counter(), Counter(), {}
    summary.refused = Counter()
    for h, ok, err in rows:
        n[h] += 1
        if ok != "ok": bad[h] += 1; first.setdefault(h, err)
        if ok == "refused": summary.refused[h] += 1
    line = "NOAA requests this build: " + (", ".join(f"{h} {n[h]}" + (f" ({bad[h]} failed)" if bad[h] else "") for h in sorted(n)) or "none")
    if whole_log:   # by script too, so a real build gives the count per script per host
        line += "\n  by script: " + "; ".join(f"{sc} " + ", ".join(f"{h} {c[h]}" for h in sorted(c)) for sc, c in sorted(per_script().items()))
    return line, n, bad, first


# ---------- requests ----------
def urlopen(url, timeout=60, data=None, headers=None):
    """GET (or POST with `data`) `url` with our user agent and gzip; returns the body (unzipped). Counted in LOG; raises as urllib does."""
    host = urllib.parse.urlsplit(url).hostname
    h = {"User-Agent": UA, "Accept-Encoding": "gzip", **(headers or {})}
    try:
        with turn(host), (_orig_urlopen or urllib.request.urlopen)(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r:
            body = r.read(); enc = (r.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip": body = gzip.decompress(body)
        elif enc == "deflate": body = zlib.decompress(body)
        note(host, True); return body
    except Exception as e:
        code = getattr(e, "code", None); note(host, False, f"{type(e).__name__}: {e}", refused=refusal(code))
        if refusal(code): run_skip(host, e)   # a refusal: no more requests to it this run (a timeout here doesn't: the downloads still try)
        raise

def newest(host, ids, getter=None, timeout=40):
    """{datasetID: newest time} for `ids` on `host`, from one small request to its allDatasets table, asked at most once per run
    (kept in NEWEST_CACHE). {} when the server won't say: then only the minimum gap applies."""
    cache = NEWEST_CACHE.format(host=host)
    try:
        got = json.load(open(cache))
        if set(ids) <= set(got.get("asked", [])): return {k: v for k, v in got["times"].items() if k in ids}
    except (OSError, ValueError, KeyError, TypeError): pass
    ids = sorted(set(ids))
    q = "datasetID,maxTime&datasetID=~" + urllib.parse.quote('"(' + "|".join(ids) + ')"', safe="")
    url = f"https://{host}/erddap/tabledap/allDatasets.csv?" + q
    try: text = (getter or urlopen)(url, timeout).decode("utf-8", "replace")
    except Exception: return {}
    times = {}
    for line in text.splitlines()[2:]:
        p = line.split(",")
        if len(p) >= 2 and p[0] in ids and p[1].strip(): times[p[0]] = p[1].strip()
    try: json.dump({"asked": ids, "times": times}, open(cache, "w"))
    except OSError: pass
    return times


def end(path=None, now=None):
    """The build's closing line and the backoff update (daily.yml runs it after the last NOAA script)."""
    state = load(path); line, n, bad, first = summary()
    try: seeded = set(open(SEEDED).read().split())
    except OSError: seeded = set()
    answered = {h for h in n if n[h] > bad[h]}
    # A rest only for refusals or server faults, and only for a host that gave no good answer at all this build. (The run's skip
    # file, DEAD_FILE, is about this run only: it is not read here.)
    failed = {h for h in summary.refused if h not in answered} - seeded
    record(state, failed, answered, first, now)
    save(state, path)
    print(line)
    for h in sorted(failed):
        print(f"  {h}: refused this build ({first.get(h)}); resting until {state['hosts'][h]['until']}")
    return line

if __name__ == "__main__":
    if sys.argv[1:2] == ["--end"]: end()
    elif sys.argv[1:2] == ["--start"]: s = load(); seed_dead(s)


# ---------- one request at a time per host, with a pause between ----------
# ERDDAP's documentation asks scripts to "just make one request at a time" and suggests "a small pause (2 seconds?)" between
# requests (https://erddap.github.io/docs/server-admin/additional-information). The other NOAA hosts publish no number, so they
# get one at a time and PAUSE_S["*"]. Threads in one script may still run side by side; they wait their turn per host.
PAUSE_S = {CW: 2.0, PFEG: 2.0, UPWELL: 2.0, "*": 0.5}
# The longest one request may hold its host's turn while its answer trickles in (seconds; the socket timeout bounds each wait for
# a byte on top). wind.py's 35 requests share one turn on the Weather Service, so one hung answer must not eat its budget.
HOLD_MAX_S = {"digital.weather.gov": 40}
_locks, _last, _guard = {}, {}, threading.Lock()
ACTIVE = Counter(); MAX_ACTIVE = Counter()   # requests open at once per host (tools/test_polite_fetch.py reads the high-water mark)

@contextlib.contextmanager
def turn(host):
    """Holds `host` for one request: waits for any other request to it in this process, then for the pause since the last one."""
    with _guard: lock = _locks.setdefault(host, threading.Lock())
    with lock:
        wait = PAUSE_S.get(host, PAUSE_S["*"]) - (time.monotonic() - _last.get(host, -1e9))
        if wait > 0: time.sleep(wait)
        ACTIVE[host] += 1; MAX_ACTIVE[host] = max(MAX_ACTIVE[host], ACTIVE[host])
        try: yield
        finally:
            ACTIVE[host] -= 1; _last[host] = time.monotonic()

def _read_all(raw, t_end, host=""):
    """The whole answer; with t_end (time.monotonic()), a TimeoutError once it passes, so a trickling answer frees the host."""
    if t_end is None: return raw.read()
    parts = []
    while True:
        if time.monotonic() > t_end: raise TimeoutError(f"{host}: no whole answer within {HOLD_MAX_S.get(host)} s")
        b = raw.read(65536)
        if not b: return b"".join(parts)
        parts.append(b)

class _Body(io.BytesIO):
    """A finished answer: the body already read (so the host is free again), with the response's status and headers."""
    def __init__(self, r, body):
        super().__init__(body); self.status = getattr(r, "status", 200); self.headers = getattr(r, "headers", {}); self.url = getattr(r, "url", "")
    def getcode(self): return self.status
    def geturl(self): return self.url
    def info(self): return self.headers


# ---------- the other scripts: one line each (`import polite; polite.install()`) ----------
PROVIDERS = ("noaa.gov", "weather.gov", "nasa.gov")   # NOAA's and NASA's hosts get our user agent and are counted
_orig_urlopen = None

def install():
    """Wraps urllib.request.urlopen for this process: requests to NOAA's and NASA's hosts carry UA, are counted in LOG, go one at a
    time per host with the pause above (the answer is read whole before the host is free), and skip hosts that are resting.
    Everything else (other sites keep their own user agent and pace) is passed through untouched."""
    global _orig_urlopen
    import socket
    if _orig_urlopen is not None: return
    _orig_urlopen = urllib.request.urlopen
    def wrapped(url, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *a, **kw):
        req = url if isinstance(url, urllib.request.Request) else urllib.request.Request(url, data=data)
        host = urllib.parse.urlsplit(req.full_url).hostname or ""
        if not host.endswith(PROVIDERS): return _orig_urlopen(url, data, timeout, *a, **kw)
        try: resting = set(open(DEAD_FILE).read().split())
        except OSError: resting = set()
        if host in resting: raise urllib.error.URLError(f"{host} failed earlier this run or is resting; skipped")
        req.add_header("User-Agent", UA)
        try:
            with turn(host):
                limit = HOLD_MAX_S.get(host); t_end = time.monotonic() + limit if limit else None
                with _orig_urlopen(req, data, timeout, *a, **kw) as raw: r = _Body(raw, _read_all(raw, t_end, host))
        except Exception as e:
            code = getattr(e, "code", None)
            note(host, False, f"{type(e).__name__}: {e}", refused=refusal(code))
            # An ERDDAP host that refuses is skipped for the rest of the run. Not the Weather Service or the CO-OPS model server: one
            # 5xx there must not stop wind.py's and model_*.py's own retries. And never a timeout (wind.py's slow chunks).
            if refusal(code) and host in ERDDAP_HOSTS: run_skip(host, e)
            raise
        note(host, True); return r
    urllib.request.urlopen = wrapped
