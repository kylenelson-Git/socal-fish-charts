"""NOAA requests, politely (Dec 13, 2026). Kyle: "Make sure we are pulling data correctly from noaa. Don't want to bug them if we
don't have to." The whole contract is in README.md, "NOAA requests: the contract"; tools/test_polite_fetch.py checks it.

With the default settings this file changes nothing about WHAT the build downloads or WHEN. It adds only:
  - who we are: every request to a NOAA, Weather Service or NASA host carries UA (with support@saltwaterdashboard.com).
    install() does it for every urllib request of a script; fetch.py and goes.py pass UA to curl; pace.py to its own opener.
  - a count: one line per request in LOG (host, ok or fail, the error, the script). `python3 polite.py --end` (daily.yml, after
    the last NOAA script) prints the build's count per host and per script, and a ::warning:: line for each host asked more
    than its BUDGET_BUILD. A budget only warns: nothing is ever skipped because of it.
Nothing here is carried from one build to the next, and nothing here can fail a build.

One optional feature, OFF by default: SFC_POLITE_HOLDS=1 (daily.yml's build env). fetch.py then asks each ERDDAP host once per
build for its datasets' newest times (one "anything new?" listing request) and keeps a once-a-day map's last copy, instead of
downloading it again, while the listing shows nothing newer than that copy and the copy is younger than its refresh window
(HOLD_REFRESH_MIN). It saves requests, at a price: a day NOAA re-posts under the same date (more passes, same time stamp) reaches
the app up to 3 h (sharp map), 6 h (water color) or 12 h (MUR) later than without it. The README gives the counts.
With the switch off none of that code runs and no listing request is made.
"""
import datetime as dt, json, os, socket, sys, urllib.parse, urllib.request
from collections import Counter

UA = "SaltwaterDashboard/1.0 (+https://kylenelson-git.github.io/socal-fish-charts; support@saltwaterdashboard.com)"
PROVIDERS = ("noaa.gov", "weather.gov", "nasa.gov")   # the hosts that get UA and are counted (and their subdomains)
LOG = os.environ.get("SFC_REQ_LOG", "/tmp/sfc-requests.log")

# Dec 24, 2026 (the spec's "Currents and buoys from NOAA's buoy center only"): coastwatch.pfeg.noaa.gov's robots.txt bars programs from
# its data downloads; the buoy center's doesn't, and it serves the same radar maps and buoys. "1" (daily.yml's default): currents.py,
# forecast_currents.py, now.py and fetch.py's buoys never ask the West Coast servers. "0" or not set: those first, as before.
ndbc_only = lambda: os.environ.get("SFC_NDBC_ONLY", "").strip() not in ("", "0")

CW, PFEG, UPWELL = "coastwatch.noaa.gov", "coastwatch.pfeg.noaa.gov", "upwell.pfeg.noaa.gov"
NDFD, NDBC_DODS, COOPS, NHC = "digital.weather.gov", "dods.ndbc.noaa.gov", "opendap.co-ops.nos.noaa.gov", "www.nhc.noaa.gov"
# The most one healthy build asks each host, a cold cache included, plus about 10%: end() warns above it, nothing more.
# Derived per script in tools/test_polite_fetch.py (section 7) and matched against a local sandbox build of Dec 13, 2026 made with
# an earlier version of this branch (tools/fixtures/noaa/build-requests-2026-12-13T0824Z.log; its fetch.py lines are not used:
# fetch.py's count comes from running its code against fake servers). A build that finds a dataset gone (the first build
# of an outage asks every address form, as main does) can go over: that is what the warning is for.
TIDES = "api.tidesandcurrents.noaa.gov"   # tides.py: 25 stations, once a week
BUDGET_BUILD = {TIDES: 28, CW: 9, PFEG: 50, UPWELL: 3, NDFD: 39, NDBC_DODS: 14 if ndbc_only() else 9, COOPS: 80, NHC: 2}


def is_provider(host):
    host = (host or "").lower()
    return any(host == p or host.endswith("." + p) for p in PROVIDERS)


# ---------- count every request ----------
def note(host, ok, err=""):
    """One line per request in LOG: host, ok or fail, the error (if any), the script's file name."""
    try:
        with open(LOG, "a") as f:
            f.write(f"{host}\t{'ok' if ok else 'fail'}\t{' '.join(str(err).split())[:200]}\t{os.path.basename(sys.argv[0] or '?')}\n")
    except OSError: pass

def read_log():
    """[host, ok|fail, error, script] per request of this run."""
    try: rows = [l.rstrip("\n").split("\t") for l in open(LOG) if l.strip()]
    except OSError: rows = []
    return [(r + [""] * 4)[:4] for r in rows]

def summary(rows=None):
    """(the build's lines, requests per host, failed per host, {script: Counter(host)})."""
    rows = read_log() if rows is None else rows
    n, bad, by = Counter(), Counter(), {}
    for h, ok, err, sc in rows:
        n[h] += 1; by.setdefault(sc or "?", Counter())[h] += 1
        if ok != "ok": bad[h] += 1
    line = "NOAA requests this build: " + (", ".join(f"{h} {n[h]}" + (f" ({bad[h]} failed)" if bad[h] else "") for h in sorted(n)) or "none")
    line += "\n  by script: " + ("; ".join(f"{sc} " + ", ".join(f"{h} {c[h]}" for h in sorted(c)) for sc, c in sorted(by.items())) or "none")
    return line, n, bad, by

def end():
    """The build's closing lines: the count per host and per script, and a ::warning:: for each host over its budget."""
    line, n, bad, by = summary()
    print(line)
    for h in sorted(n):
        if h in BUDGET_BUILD and n[h] > BUDGET_BUILD[h]:
            print(f"::warning::{h}: {n[h]} requests this build, over its budget of {BUDGET_BUILD[h]} (polite.BUDGET_BUILD; nothing was skipped)")
    return line


# ---------- the scripts' urllib requests: one line each (`import polite; polite.install()`) ----------
_orig_urlopen = None

def install():
    """Wraps urllib.request.urlopen for this process: a request to a NOAA, Weather Service or NASA host gets UA and is counted;
    nothing else changes (same timeout, same answer object, same errors, no waiting, no skipping). Other hosts pass untouched."""
    global _orig_urlopen
    if _orig_urlopen is not None: return
    _orig_urlopen = urllib.request.urlopen
    def wrapped(url, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *a, **kw):
        req = url if isinstance(url, urllib.request.Request) else urllib.request.Request(url, data=data)
        host = urllib.parse.urlsplit(req.full_url).hostname or ""
        if not is_provider(host): return _orig_urlopen(url, data, timeout, *a, **kw)
        req.add_header("User-Agent", UA)
        try: r = _orig_urlopen(req, data, timeout, *a, **kw)
        except Exception as e:
            note(host, False, f"{type(e).__name__}: {e}"); raise
        note(host, True); return r
    urllib.request.urlopen = wrapped


# ---------- optional, off by default: SFC_POLITE_HOLDS=1 ----------
holds_on = lambda: os.environ.get("SFC_POLITE_HOLDS", "0") == "1"
def holds_warning():
    """A ::warning:: line when SFC_POLITE_HOLDS is set to anything but "1", "0" or empty ("true", "yes": off, not on), else ""."""
    v = os.environ.get("SFC_POLITE_HOLDS", "")
    return "" if v in ("", "0", "1") else (f"::warning::SFC_POLITE_HOLDS={v!r} was ignored: only \"1\" turns the holds on, so they are off")
# fetch.py's once-a-day maps: dataset id, the host whose listing is asked, and the refresh window in minutes (a held copy is
# downloaded again after this long even when the listing shows nothing newer: a day NOAA re-posts under the same time).
HOLD_REFRESH_MIN = {
    "m_l3s":    ("noaacwLEOACSPOSSTL3SnrtCDaily",   CW,   180),
    "m_mur":    ("jplMURSST41",                     PFEG, 720),
    "m_S3A":    ("noaacwS3AOLCIchlaSectorDIDaily",  CW,   360),
    "m_S3B":    ("noaacwS3BOLCIchlaSectorDIDaily",  CW,   360),
    "m_S3A_CI": ("noaacwS3AOLCIchlaSectorCIDaily",  CW,   360),
    "m_S3B_CI": ("noaacwS3BOLCIchlaSectorCIDaily",  CW,   360),
    "olci_S3A": ("noaacwS3AOLCIchlaSectorDIDaily",  CW,   360),
    "olci_S3B": ("noaacwS3BOLCIchlaSectorDIDaily",  CW,   360),
    "v_N20":    ("noaacwN20VIIRSchlaSectorUSDaily", CW,   360),
    "v_N21":    ("noaacwN21VIIRSchlaSectorUSDaily", CW,   360),
    "v_AQ":     ("erdMWchla1day",                   PFEG, 360),
}

def newest(host, ids, getter=None, timeout=40):
    """{datasetID: newest time} for `ids` on `host`, from one request to its allDatasets listing. {} when it won't say (then
    nothing is held). Only called with SFC_POLITE_HOLDS=1."""
    ids = sorted(set(ids))
    q = "datasetID,maxTime&datasetID=~" + urllib.parse.quote('"(' + "|".join(ids) + ')"', safe="")
    url = f"https://{host}/erddap/tabledap/allDatasets.csv?" + q
    try:
        if getter: text = getter(url, timeout)
        else:
            install()
            with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as r: text = r.read()
        text = text.decode("utf-8", "replace")
    except Exception: return {}
    out = {}
    for line in text.splitlines()[2:]:
        p = line.split(",")
        if len(p) >= 2 and p[0] in ids and p[1].strip(): out[p[0]] = p[1].strip()
    return out

def hold_why(name, server_newest, ours_last, minutes_since_download):
    """Why feed `name`'s copy can stand this build (holds on), or None (download as usual). A copy stands only when the server's
    newest time is known and not newer than the copy's, and the copy was downloaded less than its refresh window ago."""
    if not holds_on() or name not in HOLD_REFRESH_MIN: return None
    refresh = HOLD_REFRESH_MIN[name][2]
    if not server_newest or not ours_last or minutes_since_download is None: return None
    if str(server_newest) > str(ours_last) or not (0 <= minutes_since_download < refresh): return None
    return f"nothing new on the server (newest {server_newest}, ours {ours_last}); downloaded {minutes_since_download:.0f} min ago"


if __name__ == "__main__":
    if sys.argv[1:2] == ["--end"]: end()
