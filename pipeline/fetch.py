"""Download the chart's NOAA inputs from ERDDAP into in/.

Writes in/m_l3s.csv, in/m_mur.csv, in/m_buoy.csv (required) and in/m_S3A.csv, in/m_S3B.csv,
in/olci_S3A.csv, in/olci_S3B.csv (chlorophyll, optional; in/CHL_OK is written when all four are good, or when NOAA-21 can stand alone), and
in/v_N20.csv, in/v_N21.csv (NOAA-20/21 VIIRS chlorophyll) and in/v_AQ.csv (NASA's Aqua MODIS chlorophyll, v0.18.1): extras,
they only fill Sentinel-3's cloud gaps.
Then goes.py fetches GOES-West's hourly sea temperatures for the same days (in/goes_YYYY-MM-DD.nc, Dec 11, 2026), which fill the
temperature map's cloud gaps; an extra that never fails the build.
Every request is tried on each listed server, with both latitude orders and two time forms, until one works.
fetch_report.json records the URL, rows and dates of each file. Exit code 0 = temperature + buoy inputs good.

When NOAA has a bad day (v0.8.0). A feed is never swapped for a different product: a different blend or satellite would change
what the chart means without saying so. Instead:
  - a dropped connection is tried again (up to 3 times per address), then the next server;
  - in/ is carried from run to run (the cache step in daily.yml), so when a feed won't download, its last good copy is used,
    for up to MAX_AGE_H hours, and the app says so in a "Heads up" line (heads.py);
  - in/status.json remembers, per feed, the last good download and since when NOAA's servers have answered "unknown
    datasetID" or "not found" for it. After 36 hours of that, the Heads up says it may have been retired or renamed.
The Met Office's OSTIA (copernicus.py) is no longer a stand-in for the blend; --ostia-only stays as a manual test.
Usage: python3 fetch.py            (download)
       python3 fetch.py --local DIR (copy already-downloaded files from DIR instead, for testing)
       python3 fetch.py --ostia-only (just download OSTIA into in/m_mur.csv: the weekly Copernicus login check)
       SFC_FORCE_OSTIA=1 python3 fetch.py (skip NOAA's blends and chlorophyll so the chart is built from OSTIA: a test)
"""
import csv, datetime as dt, json, math, os, re, shutil, subprocess, sys, time, urllib.parse
import polite
UA = polite.UA   # Dec 13, 2026: the app, its public address and support@saltwaterdashboard.com (polite.py)
T_START = time.monotonic()
LIMIT_S = 900   # daily.yml: timeout 900 python3 fetch.py (the hard limit; the NDBC fallback ends before it)
from big_cfg import LON0, LAT0, LON1, LAT1      # the chart box; every download below follows it

SRV = {"cw": "https://coastwatch.noaa.gov/erddap", "pfeg": "https://coastwatch.pfeg.noaa.gov/erddap",
       "upwell": "https://upwell.pfeg.noaa.gov/erddap"}
NOW = dt.datetime.now(dt.timezone.utc)
day = lambda n: (NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d")

def enc(q):
    for a, b in (("[", "%5B"), ("]", "%5D"), ("(", "%28"), (")", "%29"), (">", "%3E"), ("<", "%3C"), (" ", "%20")):
        q = q.replace(a, b)
    return q

# Sentinel-3's West Coast sector (SectorDI, both satellites) stops at 120.036 W, short of the chart's west edge since v0.18
# (120.6 W, past San Miguel Island), and ERDDAP refuses a request that starts outside a dataset. So the big Sentinel-3 request
# starts at the first point of its own 0.02-degree lattice inside the sector: big_chl.py places rows by their lat/lon, and
# VIIRS (SectorUS, which covers the whole box) fills the strip west of it.
S3_WEST = -120.03625
def east_of(start, step, edge):
    """The first point of the lattice start + k*step (k >= 0) at or east of edge."""
    return round(start + max(0, math.ceil(round((edge - start) / step, 6))) * step, 5)

# Each dataset is asked only on the server that hosts it (Dec 13, 2026). coastwatch.pfeg.noaa.gov answers "unknown datasetID" for
# Sentinel-3's SectorDI, and passes a request for ACSPO L3S's data through to coastwatch.noaa.gov (answering with that server's
# answer, its 404 page included), so the pfeg addresses for coastwatch.noaa.gov's datasets are no longer asked. MUR, Aqua and the
# buoys keep both of their servers (each lists them).
# griddap: (out name, dataset id, servers, variables, time hour, days back, other dims [(hi, stride, lo) per lat; lon], has altitude)
GRID = [
    ("m_l3s", "noaacwLEOACSPOSSTL3SnrtCDaily", ["cw"], ["sea_surface_temperature", "quality_level"], "12:00:00", 6,
     (LAT1 + 0.01, 1, LAT0 - 0.01), (LON0 - 0.01, 1, LON1 + 0.01), False, True),
    ("m_mur", "jplMURSST41", ["pfeg", "upwell"], ["analysed_sst"], "09:00:00", 6,
     (LAT1, 2, LAT0), (LON0, 2, LON1), False, True),
    ("m_S3A", "noaacwS3AOLCIchlaSectorDIDaily", ["cw"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (east_of(LON0 + 0.00125, 0.02, S3_WEST), 8, LON1 + 0.00125), True, False),
    ("m_S3B", "noaacwS3BOLCIchlaSectorDIDaily", ["cw"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (east_of(LON0 + 0.00125, 0.02, S3_WEST), 8, LON1 + 0.00125), True, False),
    # Dec 15, 2026: sector CI, the neighbor west of DI, covers the chart's western strip (19,507 of 20,276 cells on Dec 4-5 had no
    # Sentinel-3 value). Optional: big_chl.py joins it to DI by s3join.py (DI wins on overlap). Its lattice is DI's, east end
    # 119.97875 W: CI's own east limit is 119.96375 W (ERDDAP refuses a request past it), and this is the last point of the lattice
    # at or west of it, still 0.057 deg east of DI's west edge so the two overlap.
    ("m_S3A_CI", "noaacwS3AOLCIchlaSectorCIDaily", ["cw"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (round(LON0 + 0.00125, 5), 8, round(LON0 + 0.00125 + 31 * 0.02, 5)), True, False),
    ("m_S3B_CI", "noaacwS3BOLCIchlaSectorCIDaily", ["cw"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (round(LON0 + 0.00125, 5), 8, round(LON0 + 0.00125 + 31 * 0.02, 5)), True, False),
    ("olci_S3A", "noaacwS3AOLCIchlaSectorDIDaily", ["cw"], ["chlor_a"], None, 16,
     (33.55875, 4, 32.99875), (-118.15125, 4, -117.25125), True, False),
    ("olci_S3B", "noaacwS3BOLCIchlaSectorDIDaily", ["cw"], ["chlor_a"], None, 16,
     (33.55875, 4, 32.99875), (-118.15125, 4, -117.25125), True, False),
    # NOAA-20 and NOAA-21 VIIRS chlorophyll, early-afternoon passes (Sentinel-3 is mid-morning, often under the marine layer):
    # 750 m on a 0.0075-deg grid, sampled every third pixel (0.0225 deg). Optional: big_chl.py fills Sentinel-3's cloud gaps
    # with them, matched to Sentinel-3's level, as long as its hidden-look test says they help.
    ("v_N20", "noaacwN20VIIRSchlaSectorUSDaily", ["cw"], ["chlor_a"], None, 16,
     (round(LAT1 + 0.00625, 5), 3, round(LAT0 - 0.00375, 5)), (round(LON0 - 0.00625, 5), 3, round(LON1 + 0.00375, 5)), True, False),
    ("v_N21", "noaacwN21VIIRSchlaSectorUSDaily", ["cw"], ["chlor_a"], None, 16,
     (round(LAT1 + 0.00625, 5), 3, round(LAT0 - 0.00375, 5)), (round(LON0 - 0.00625, 5), 3, round(LON1 + 0.00375, 5)), True, False),
    # NASA's Aqua MODIS chlorophyll from NOAA CoastWatch's West Coast node (v0.18.1): one map a day stamped noon UTC (the
    # afternoon pass), on a 0.0125-deg grid with 0-360 longitudes and latitudes running south to north, sampled every second
    # pixel (0.025 deg). A third gap filler, matched and tested like VIIRS; added when NOAA's VIIRS chlorophyll stalled on
    # Dec 2, 2026 while Aqua kept posting.
    ("v_AQ", "erdMWchla1day", ["pfeg", "upwell"], ["chlorophyll"], "12:00:00", 16,
     (LAT0, 2, LAT1), (round(LON0 + 360, 4), 2, round(LON1 + 360, 4)), True, True),
]
EXPECT = {"m_l3s": ["time", "latitude", "longitude", "sea_surface_temperature", "quality_level"],
          "m_mur": ["time", "latitude", "longitude", "analysed_sst"],
          "m_buoy": ["station", "longitude", "latitude", "time", "WTMP", "station_name"]}
for k in ("m_S3A", "m_S3B", "m_S3A_CI", "m_S3B_CI", "olci_S3A", "olci_S3B", "v_N20", "v_N21"): EXPECT[k] = ["time", "altitude", "latitude", "longitude", "chlor_a"]
EXPECT["v_AQ"] = ["time", "altitude", "latitude", "longitude", "chlorophyll"]
MIN_TIMES = {"m_l3s": 3, "m_mur": 3, "m_buoy": 100, "m_S3A": 1, "m_S3B": 1, "m_S3A_CI": 1, "m_S3B_CI": 1, "olci_S3A": 1, "olci_S3B": 1, "v_N20": 1, "v_N21": 1, "v_AQ": 1}

NUMERIC_CHECKED = ("m_S3A_CI", "m_S3B_CI")
def grid_urls(ds, servers, vs, hh, back, la, lo, alt, daily):
    lat_forms = [f"[({la[0]}):{la[1]}:({la[2]})]", f"[({la[2]}):{la[1]}:({la[0]})]"]
    lon = f"[({lo[0]}):{lo[1]}:({lo[2]})]"
    if daily:   # one map per day: the newest `back` days, by index, else by date
        t_forms = [f"[last-{back - 1}:1:last]", f"[({day(back + 1)}T{hh}Z):1:(last)]"]
    else:       # several passes per day: everything since `back` days ago
        t_forms = [f"[({day(back)}T00:00:00Z):1:(last)]"]
    for s in servers:
        for tf in t_forms:
            for lf in lat_forms:
                dims = tf + ("[(0.0)]" if alt else "") + lf + lon
                yield f"{SRV[s]}/griddap/{ds}.csv?" + enc(",".join(v + dims for v in vs))

def buoy_urls():
    q = (f"station,longitude,latitude,time,WTMP,station_name&time>={day(8)}T00:00:00Z"
         f"&longitude>={LON0}&longitude<={LON1}&latitude>={LAT0}&latitude<={LAT1}")
    for s in ("pfeg", "upwell"):
        yield f"{SRV[s]}/tabledap/cwwcNDBCMet.csv?" + enc(q)

def check(name, path):
    try:   # a file that can't be read (a stray byte, a field over csv's 131072-byte limit) is a failed check, never an exception
        with open(path, newline="") as f:
            rows = list(csv.reader(f))
    except (UnicodeDecodeError, csv.Error, OSError) as e: return False, f"unreadable: {type(e).__name__}"
    if len(rows) < 3: return False, "no data rows"
    hdr = rows[0]
    if hdr != EXPECT[name]: return False, f"unexpected columns {hdr}"
    ti = hdr.index("time"); times = sorted({r[ti] for r in rows[2:] if len(r) > ti})
    if len(times) < MIN_TIMES[name]: return False, f"only {len(times)} time steps"
    if name in NUMERIC_CHECKED:   # an optional feed must parse: one bad number would stop big_chl.py (Dec 15, 2026 review)
        ix = [hdr.index(c) for c in ("latitude", "longitude", "chlor_a")]
        for r in rows[2:]:
            try:
                for i in ix: float(r[i] or "nan")
            except (ValueError, IndexError): return False, "unparsable number"
    info = {"rows": len(rows) - 2, "times": len(times), "first": times[0], "last": times[-1]}
    if "WTMP" in hdr:
        si = hdr.index("station"); wi = hdr.index("WTMP")
        info["stations_with_wtmp"] = len({r[si] for r in rows[2:] if r[wi] not in ("", "NaN")})
    return True, info

BUDGET = 200   # seconds per file: a hung ERDDAP server must not hold up the whole update (the live copy is reused instead)
# A server that blocks (403), throttles (429), errors (5xx), stalls before sending a byte, or won't connect is written here
# and skipped by every later download this run (currents.py and now.py read the same file), so one block costs seconds, not
# minutes per file. A 400 or 404 is about one query and a slow transfer is still a live server, so those don't count.
DEAD_FILE = os.environ.get("SFC_DEAD_FILE", "/tmp/sfc-dead-hosts.txt")
# Dec 15, 2026: a 403 gets ONE more try at the same address after RETRY_403_S seconds, once per host per build, when the file's
# budget still holds the pause and 30 s of transfer (MUR failed on 2 of 10 builds with 403 from coastwatch.pfeg on every request).
# A second 403 marks the host dead as before. 429 and 5xx already get curl's own one retry (--retry 1).
RETRY_403_S = 20
_polite_retried = set()
def dead_hosts():
    try: return set(open(DEAD_FILE).read().split())
    except OSError: return set()

DROPPED = (18, 52, 55, 56, 92)   # curl: partial file, empty reply, send/receive failure, HTTP/2 stream error
_known = {}
def dataset_known(u):
    """Asks the server's own listing whether the dataset in this address exists: True, False, or None when it can't be told."""
    m = re.match(r"(https://[^/]+/erddap)/(?:griddap|tabledap)/([^.?/]+)\.", u or "")
    if not m: return None
    key = m.group(1) + "/" + m.group(2)
    if key not in _known:
        p = subprocess.run(["curl", "-A", UA, "-sS", "-L", "--connect-timeout", "15", "-m", "30", "-o", os.devnull, "-w", "%{http_code}", f"{m.group(1)}/info/{m.group(2)}/index.csv"], capture_output=True, text=True)
        code = p.stdout.strip()[-3:]
        polite.note(urllib.parse.urlsplit(m.group(1)).hostname, code in ("200", "404"), f"info page: HTTP {code}")
        _known[key] = True if code == "200" else False if code == "404" else None
    return _known[key]
def unknown_answer(stderr, body, url=None):
    """True when the server says the dataset itself is gone: ERDDAP's "Currently unknown datasetID", or page-not-found.
    ERDDAP also answers 404 to a query with no rows in range, which is about the query, not the dataset; and
    coastwatch.noaa.gov answers every 404 with the same web page and no reason. So a 404 without a reason is settled by
    asking the server's dataset listing (dataset_known)."""
    b = (body or "").lower()
    if "unknown datasetid" in b: return True
    if not re.search(r"error: 404\b", stderr or "") or "matching results" in b or "query error" in b: return False
    return dataset_known(url) is False

# ---------- last good copies and the per-feed status (in/status.json), carried between runs ----------
STATUS = "in/status.json"
MAX_AGE_H = {"m_buoy": 24}   # how old a last good copy may be and still be used (hours); satellites and blends: 72
iso = lambda t=None: (t or NOW).strftime("%Y-%m-%dT%H:%MZ")
def hours_since(s):
    try: return (NOW - dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)).total_seconds() / 3600
    except (TypeError, ValueError): return None
def load_status():
    try: st = json.load(open(STATUS)); return st if isinstance(st, dict) else {}
    except (OSError, ValueError): return {}
def settle(name, report, status):
    """After the download attempts for one feed: note the result in the status, and when the download failed, fall back to the
    feed's last good copy (kept as in/NAME.last) if there is one and it isn't too old. Never to another product."""
    st, r, last = status.setdefault(name, {}), report.get(name, {}), f"in/{name}.last"
    via = {"via": st["via"]} if nasa_in_hand(st) else {}   # the copy in hand is NASA's (l3s_nasa.py)
    box = [LON0, LAT0, LON1, LAT1]   # a copy saved for another chart box (v0.18 widened it) can't stand in: it doesn't cover this one
    if r.get("held"): return True   # SFC_POLITE_HOLDS=1: not downloaded this build; the copy and its status stand as they are
    if r.get("ok") and (not r.get("via") or r.get("nasa_first")):
        st.update(good=iso(), fails=0, unknownSince=None, box=box); st.pop("error", None)
        for k in ("via", "via_good"): st.pop(k, None)
        if r.get("via"): st.update(via=r["via"], via_good=st["good"])   # NASA is this map's first source: nothing failed
        if os.path.exists(last): os.remove(last)
        return True
    st["fails"] = st.get("fails", 0) + 1; st["tried"] = iso()
    if r.get("unknown"): st["unknownSince"] = st.get("unknownSince") or iso()
    errs = r.get("errors") or []; st["error"] = (str(errs[-1].get("curl") or errs[-1].get("check") or "")[-160:] if errs and isinstance(errs[-1], dict) else str(errs[-1])[-160:] if errs else "no answer")
    if r.get("ok"):   # NASA's copy stands in: how long NOAA has been failing (above) is kept
        st.update(good=iso(), box=box, via=r["via"]); st["via_good"] = st["good"]
        if r.get("noaa_ok"): st["unknownSince"] = None; st.pop("error", None)   # NOAA answered, a day behind (fails stays, so SFC_POLITE_HOLDS never holds NASA's copy)
        if os.path.exists(last): os.remove(last)
        return True
    age = hours_since(st.get("good"))
    if os.path.exists(last) and st.get("box") != box: os.remove(last); print(f"{name}: the last good copy is for another chart box, so it can't stand in")
    if os.path.exists(last) and age is not None and age <= MAX_AGE_H.get(name, 72):
        ok, info = check(name, last)
        if ok and nasa_copy_old(name, st, info): ok = False; os.remove(last); print(f"{name}: NASA's copy is too old to stand in (newest day {info['last'][:10]})")
        if ok:
            os.replace(last, f"in/{name}.csv")
            report[name] = {"ok": True, "stale": True, "from": st["good"], "url": "last good copy", "unknown": bool(r.get("unknown")), **via, **info}
            print(f"KEEP {name}: download failed, using the last good copy from {st['good']} ({age:.0f} h old)"); return True
    if os.path.exists(last) and (age is None or age > MAX_AGE_H.get(name, 72)): os.remove(last)   # too old to stand in
    return False

def get(name, urls, report, known_gone=False, end=None):
    """Downloads feed `name` from the first of `urls` that works. known_gone (Dec 13, 2026): NOAA said in an earlier build that it
    doesn't recognize the dataset (status unknownSince). Then its info page is asked first, once per dataset and server this run
    (dataset_known). Where that page answers 404, only the first data address on that server is asked (its info page and its data
    can disagree: NOAA's server has listed a dataset late while serving it), not every address form; a page that is slow or
    errors means "ask every form"; a server already skipped this run is skipped as before, without asking its info page.
    end (feed_end()): seconds into the build after which nothing is started for this feed, and its last good copy stands in."""
    room = lambda: min(BUDGET - (dt.datetime.now().timestamp() - t0), end - elapsed_s() if end else BUDGET)
    if end and end - elapsed_s() < 20:
        report[name] = {"ok": False, "errors": [{"curl": "no time left this build"}], "unknown": False}; print(f"FAIL {name}: no time left this build"); return False
    if known_gone:
        urls, keep, firsts = list(urls), [], set()
        for u in urls:
            h = urllib.parse.urlsplit(u).hostname
            if h in dead_hosts() or dataset_known(u) is not False: keep.append(u)
            elif h not in firsts: firsts.add(h); keep.append(u)   # the info page says gone: its first data address only
        urls = keep
    tmp = f"in/.{name}.part"; errs = []; t0 = dt.datetime.now().timestamp()
    for u in urls:
        host = urllib.parse.urlsplit(u).hostname
        if host in dead_hosts(): errs.append({"url": u, "curl": f"{host} failed earlier this run; skipped"}); continue
        left = room()
        if left < 20: errs.append({"url": u, "curl": "time budget used up"}); break
        if os.path.exists(tmp): os.remove(tmp)   # so a stalled try is seen as zero bytes, not the last try's leftovers
        # --retry-max-time 30: a quick hiccup (503) gets one more try, a 150-second stall doesn't
        for attempt in range(3):   # a connection dropped part-way (curl 18, 52, 55, 56, 92) gets two more tries at the same address
            left = room()
            if os.path.exists(tmp): os.remove(tmp)
            p = subprocess.run(["curl", "-A", UA, "-sS", "-L", "--fail-with-body", "--connect-timeout", "20", "-m", str(int(max(10, min(150, left)))), "--retry", "1", "--retry-delay", "3",
                                "--retry-max-time", "30", "-o", tmp, u], capture_output=True, text=True)
            polite.note(host, p.returncode == 0, (p.stderr.strip().splitlines() or [""])[-1][-160:])
            if p.returncode not in DROPPED or attempt == 2 or left < 40: break
            print(f"     {name}: connection dropped (curl {p.returncode}), trying again"); time.sleep(3)
        left = room()
        if p.returncode == 22 and re.search(r"error: 403\b", p.stderr) and host not in _polite_retried and left - RETRY_403_S >= 30:
            _polite_retried.add(host)
            print(f"     {name}: {host} answered 403; one more try in {RETRY_403_S} s"); time.sleep(RETRY_403_S)
            left = room()
            if os.path.exists(tmp): os.remove(tmp)
            p = subprocess.run(["curl", "-A", UA, "-sS", "-L", "--fail-with-body", "--connect-timeout", "20", "-m", str(int(max(10, min(150, left)))), "--retry", "1", "--retry-delay", "3",
                                "--retry-max-time", "30", "-o", tmp, u], capture_output=True, text=True)
            polite.note(host, p.returncode == 0, (p.stderr.strip().splitlines() or [""])[-1][-160:])
        if p.returncode != 0:
            body = open(tmp, errors="replace").read(300) if os.path.exists(tmp) else ""
            errs.append({"url": u, "curl": p.stderr.strip()[-300:], "body": body.replace("\n", " "), "unknown": unknown_answer(p.stderr, body, u)})
            stalled = p.returncode == 28 and not (os.path.exists(tmp) and os.path.getsize(tmp) > 0)   # a slow but live transfer isn't a dead server
            if p.returncode in (6, 7, 35) or stalled or re.search(r"error: (403|429|5\d\d)\b", p.stderr):
                with open(DEAD_FILE, "a") as f: f.write(host + "\n")
            continue
        ok, info = check(name, tmp)
        if ok:
            os.replace(tmp, f"in/{name}.csv"); report[name] = {"ok": True, "url": u, **info}
            print(f"OK   {name}: {info}"); return True
        errs.append({"url": u, "check": info})
    if any("CONNECT tunnel failed, response 403" in e.get("curl", "") for e in errs):
        report.setdefault("blocked_by_proxy", []).append(name)
    answered = [e for e in errs if "unknown" in e]   # addresses a server actually answered (not skipped, not out of time)
    report[name] = {"ok": False, "errors": errs[-4:], "unknown": bool(answered) and all(e["unknown"] for e in answered)}
    print(f"FAIL {name}{' (NOAA does not recognize the dataset)' if report[name]['unknown'] else ''}: {json.dumps(errs[-2:])[:900]}")
    return False

# fetch.py runs under a hard limit (LIMIT_S, daily.yml). After the NDBC buoy fallback it still settles every feed (falling back to
# last good copies), writes the status, runs GOES and writes the report; killed before the end, the whole chart build is lost.
# Measured Dec 13, 2026 (sandbox, real file sizes, every feed on its last good copy): the settling and writing take at most 2.8 s;
# the writing after GOES well under 0.1 s.
NDBC_MARGIN_S = 10   # the NDBC fallback ends this long before the hard limit (the 2.8 s measured, with room for a slower runner)
GOES_END_S = 10      # GOES ends this long before the hard limit (its own files and the report after it)
elapsed_s = lambda: time.monotonic() - T_START
# With the buoys read before the water color (SFC_NDBC_ONLY), the feeds share what is left: a download is not started after these, and one
# that is running ends at most about 35 s later (curl's own second try). The chart needs the buoys; without a water color it keeps the last good copy.
MAPS_END_S = 700     # the two temperature maps from NOAA: the buoys still get 150 s
COLOR_END_S = 760    # the water color: NASA as the stand-in (SFC_NASA_FIRST=0), GOES and the settling still fit
feed_end = lambda name: None if not polite.ndbc_only() else MAPS_END_S if name in NASA_COPY else COLOR_END_S

def ndbc_limit(elapsed=None):
    """Seconds the NDBC buoy fallback may run (E): until NDBC_MARGIN_S before the hard limit. A fallback stopped there would have
    left main no time to settle the feeds before the same limit killed the build. Main's pace is kept (6 files at a time, 90 s
    each: ndbc.py)."""
    elapsed = elapsed_s() if elapsed is None else elapsed
    return max(0.0, LIMIT_S - NDBC_MARGIN_S - elapsed)

def goes_budget(elapsed=None):
    """GOES's budget after the fallback (E): its own BUDGET_S, or what is left before the hard limit less GOES_END_S if that is
    less. On main GOES always had BUDGET_S: after a late fallback the build could be killed in GOES and lost. GOES stops earlier
    only where main would have been killed, or within the last GOES_END_S; it skips a day when under 15 s are left (goes.py)."""
    import goes
    elapsed = elapsed_s() if elapsed is None else elapsed
    return int(max(0, min(goes.BUDGET_S, LIMIT_S - GOES_END_S - elapsed)))

# ---------- off by default: SFC_L3S_NASA=1 and SFC_MUR_NASA=1, NASA's copies of the sharp map and of the gap-free blend when NOAA's
# servers fail (l3s_nasa.py, Dec 22, 2026; mur_nasa.py, Dec 24, 2026) ----------
def nasa_budget(elapsed=None):
    """Seconds NASA's copy may take: its own BUDGET_S, or what is left before the NDBC fallback's own end (see above)."""
    import l3s_nasa
    return min(l3s_nasa.BUDGET_S, ndbc_limit(elapsed))

def nasa_in_hand(st):
    """Is the copy in hand NASA's? Code from before this one renews `good` and leaves `via`, so after a rollback `via` alone could credit NOAA's map to NASA."""
    return bool(st.get("via")) and st.get("via_good") == st.get("good")

NASA_COPY = {"m_l3s": "l3s_nasa", "m_mur": "mur_nasa"}   # the feeds NASA can stand in for, and the module that says how
def nasa_copy_old(name, st, info):
    """NASA's copy in hand whose newest day is past that map's MAX_DAY_H (84 hours; the blend 132): asking the catalog renews `good`, so the 72 hours alone wouldn't end it."""
    if not nasa_in_hand(st): return False
    import importlib, l3s_nasa
    old = importlib.import_module(NASA_COPY[name]).MAX_DAY_H
    return l3s_nasa.too_old(info["last"], NOW, max(old, NASA_KEPT_H) if nasa_is_first(name) else old)

def from_nasa(name, status, report, env):
    """After NOAA's sharp map (l3s_nasa.py) or the gap-free blend (mur_nasa.py): when it failed, NASA's copy of the same map if it is newer than ours or ours is too old to use. When NOAA
    answered with an older newest day than the NASA copy in hand, NASA's stays (and is kept up to date) until NOAA catches up. When
    NOAA answered with a map past l3s_nasa.MAX_DAY_H (it stalled), NASA's is taken only if it is newer. Any failure leaves things as they were."""
    module = NASA_COPY[name]; st, last, part, wrong = status.setdefault(name, {}), f"in/{name}.last", f"in/.{name}.nasa.part", f"{module}_error"
    r, age, ok, info = report.get(name, {}), hours_since(st.get("good")), False, {}; back, stalled = bool(r.get("ok")), False
    try:
        import importlib, l3s_nasa
        src = importlib.import_module(module)
        if os.path.exists(last) and st.get("box") == [LON0, LAT0, LON1, LAT1] and age is not None and age <= MAX_AGE_H.get(name, 72):
            ok, info = check(name, last); ok = ok and not nasa_copy_old(name, st, info)   # (past that age even NOAA's older day is better: its chart says how old it is)
        ours = info.get("last") if ok else None
        if back and not (ok and nasa_in_hand(st) and info["last"] > r["last"]):   # NOAA's map is the one in use
            if not l3s_nasa.too_old(r["last"], NOW): st.pop("nasa_refused", None); return
            ok, ours, stalled = True, r["last"], True
        refused = st.setdefault("nasa_refused", {})
        try: new = l3s_nasa.stand_in(part, ours, ok, refused, now=NOW, env=env, budget=nasa_budget(), src=src, ours_n=info.get("times") if ok and nasa_in_hand(st) else None)
        except l3s_nasa.NasaError as e:
            if not back or stalled: raise
            new = False; report[wrong] = str(e)[-300:]; print(f"     {name}: NASA wasn't any help ({e})")
        if stalled: print(f"     {name}: NOAA answers, but its newest day is {r['last'][:10]}")
        elif back: print(f"     {name}: NOAA is back, but its newest day ({r['last'][:10]}) is older than NASA's copy")
        if not new and (stalled or not nasa_in_hand(st)): print(f"     {name}: NASA's copy is no newer than ours"); return
        if new:
            good, info = check(name, part)
            if not good: raise RuntimeError(f"check: {info}")
            os.replace(part, f"in/{name}.csv")
        else: shutil.copy(last, f"in/{name}.csv")
        report[name] = {"ok": True, "via": "NASA", "url": f"NASA PO.DAAC {src.SHORT_NAME}", "unknown": bool(r.get("unknown")), "errors": r.get("errors") or [], **({"noaa_ok": True} if back else {}), **info}
        print(f"OK   {name} (NASA's copy{', nothing newer to take' if not new else ''}): {info}")
    except Exception as e:  # noqa: BLE001
        report[wrong] = str(e)[-300:]; print(f"FAIL {name} (NASA's copy): {str(e)[-300:]}")
    finally:
        if os.path.exists(part): os.remove(part)

# ---------- SFC_NASA_FIRST=1, daily.yml's default (Dec 24, 2026): NOAA's servers bar scripted downloads in robots.txt, NASA offers them ----------
def nasa_is_first(name):
    """The map's own switch must be on too: it hands over the login."""
    import importlib
    return os.environ.get("SFC_NASA_FIRST", "0").strip() not in ("", "0") and name in NASA_COPY and os.environ.get(importlib.import_module(NASA_COPY[name]).SWITCH, "0") == "1"

NASA_KEPT_H = 132    # asked first, NASA's copy is the usual one and lasts as NOAA's did: 72 hours kept, its newest day up to 60 hours old when downloaded
NASA_SHARE_S = 150   # both maps together: a NASA that hangs costs the build no more than this
BLEND_S = 60         # of which kept for the blend, asked second: there is no chart without it
BUOYS_S = 300        # the buoys' own limit when they come before the water color
SHORT_N = 5          # of 6 days: with fewer NOAA is asked too
nasa_spent = [0.0]
def beats(a, b, enough):
    """Map `a` before map `b` (check()'s info): one with enough days, none of them stalled, before one without, then the newest day, then the fuller."""
    import l3s_nasa
    rank = lambda m: (m["times"] >= enough and not l3s_nasa.too_old(m["last"], NOW), m["last"][:10], m["times"])
    return rank(a) > rank(b)

# ---------- off by default (Dec 28, 2026; the spec's "Stop asking NOAA's West Coast server: the requirement"; README, "Leaving NOAA's West Coast server") ----------
quiet_on = lambda: os.environ.get("SFC_MUR_QUIET", "0").strip() == "1"   # the blend: NOAA isn't asked while the copy in hand is as fresh as usual
baja_on = lambda env=None: (os.environ if env is None else env).get("SFC_BAJA_NASA", "0").strip() == "1"   # Baja's temperatures from NASA (baja_nasa.py)
def wanted(name, env=None):
    """SFC_AQUA=0: Aqua's water color isn't asked for. big_chl.py's own test left it out of 123 of 162 builds (Dec 13 to 27, 2026) and it never made the map closer."""
    return name != "v_AQ" or (os.environ if env is None else env).get("SFC_AQUA", "1").strip() != "0"

def drop(name, status):
    """A feed that isn't wanted: its last copy and its record go, so nothing old gets into the map."""
    status.pop(name, None)
    if os.path.exists(f"in/{name}.last"): os.remove(f"in/{name}.last")

def baja_map(status, report, env):
    """Baja's newest day from NASA into in/baja_mur.npz, for baja.py. Last, with what time is left: the chart never waits for it."""
    try:
        import baja_nasa
        print(f"Baja's map (NASA): {baja_nasa.update('in', status.setdefault('baja_refused', {}), env, NOW, min(baja_nasa.BUDGET_S, LIMIT_S - BAJA_END_S - elapsed_s()))}")
    except Exception as e:  # noqa: BLE001
        report["baja_nasa_error"] = str(e)[-300:]; print(f"FAIL Baja's map (NASA): {str(e)[-300:]}")
    json.dump(status, open(STATUS, "w"), indent=1)
AGAIN_H, LAST_H = 6, 24   # quiet: with a late map in hand NOAA is asked for the same day again after this many hours, but every build in the map's last hours of use
def noaa_can_wait(st, best, fresh, src):
    """Quiet (SFC_MUR_QUIET=1): was NOAA asked lately with this same newest day in hand? `best`: the map we'd use without it. `fresh`: just checked with NASA (else its 72 hours run)."""
    was = st.get("asked_noaa") or {}; ago = hours_since(was.get("at"))
    if ago is None or ago >= AGAIN_H or best["last"][:10] not in (was.get("days") or []): return False
    import l3s_nasa
    return not l3s_nasa.too_old(best["last"], NOW, src.MAX_DAY_H - LAST_H) and (fresh or (hours_since(st.get("good")) or 0) <= MAX_AGE_H.get("m_mur", 72) - LAST_H)
BAJA_END_S = 20      # it ends this long before the hard limit

def nasa_first(name, urls, status, report, env):
    """The sharp map or the blend from NASA; NOAA is asked only when that fails or NASA's newest day is late (LATE_H), and the newer of the
    two is used, on the same day the fuller one, NASA's when they are alike. Never a step back from a copy in hand that is still good."""
    import importlib, l3s_nasa
    src = importlib.import_module(NASA_COPY[name]); st, last, part, wrong = status.setdefault(name, {}), f"in/{name}.last", f"in/.{name}.nasa.part", f"{NASA_COPY[name]}_error"
    age, hand, mine, why = hours_since(st.get("good")), None, None, None
    if os.path.exists(last) and st.get("box") == [LON0, LAT0, LON1, LAT1] and age is not None and age <= MAX_AGE_H.get(name, 72):
        ok, info = check(name, last); hand = info if ok and not nasa_copy_old(name, st, info) else None
    t0 = time.monotonic()
    try:
        theirs = nasa_in_hand(st); ours = hand["last"] if hand else None
        if hand and not theirs and st.get("nasa_less") != hand["last"][:10]: ours = iso(dt.datetime.fromisoformat(ours.replace("Z", "+00:00")) - dt.timedelta(days=1))[:10] + ours[10:]   # NOAA's copy gives way to NASA's of the same day, once: when NASA's was the shorter it waits for a newer day
        usable = bool(hand) and (theirs or not l3s_nasa.too_old(hand["last"], NOW))   # NOAA's stalled map in hand holds back nothing newer
        try:
            if l3s_nasa.stand_in(part, ours, usable, st.setdefault("nasa_refused", {}), now=NOW, env=env, budget=min(nasa_budget(), NASA_SHARE_S - nasa_spent[0] - (BLEND_S if name == "m_l3s" and nasa_is_first("m_mur") else 0)), src=src, ours_n=hand.get("times") if hand and theirs else None):
                ok, info = check(name, part)
                if not ok: raise RuntimeError(f"check: {info}")
                if hand and (info["last"][:10], info["times"] if not theirs else 9) < (hand["last"][:10], hand["times"] if not theirs else 0):
                    st["nasa_less"] = hand["last"][:10]; raise RuntimeError(f"NASA's {info['times']} days to {info['last'][:10]} are less than the copy in hand")
                mine = info
            elif theirs: shutil.copy(last, part); mine = hand
            else: why = "NASA has no newer day than the copy in hand"
        except Exception as e:  # noqa: BLE001
            why = str(e)[-300:]; report[wrong] = why; print(f"FAIL {name} (NASA, asked first): {why}")
        nasa_spent[0] += time.monotonic() - t0
        late = bool(mine) and l3s_nasa.too_old(mine["last"], NOW, src.LATE_H)
        if late: print(f"     {name}: NASA's newest day is {mine['last'][:10]}, later than usual; asking NOAA too")
        short = bool(mine) and mine["times"] < SHORT_N
        was = st.get("asked_noaa") or {}
        if short and mine is hand and not late and name == "m_mur" and quiet_on() and was.get("answered") and mine["last"][:10] in was["days"]: short = False   # NOAA had nothing better for these same days
        if short: print(f"     {name}: NASA gave only {mine['times']} days; asking NOAA too")
        if not mine and name == "m_mur" and quiet_on():
            if hand and not l3s_nasa.too_old(hand["last"], NOW, src.LATE_H):   # as fresh as this map ever is: kept, and its 72 hours still count from its download (settle(): held)
                os.replace(last, f"in/{name}.csv"); report[name] = {"ok": True, "held": True, "url": "the copy in hand", "unknown": False, "errors": [], **({"via": "NASA"} if theirs else {}), **hand}
                print(f"KEEP {name}: {why}; NOAA isn't asked, the copy in hand reaches {hand['last'][:10]}"); return
        ask, quiet = not mine or late or short, name == "m_mur" and quiet_on()
        if ask and quiet and (mine or hand) and noaa_can_wait(st, mine or hand, bool(mine), src):
            ask = False; print(f"     {name}: NOAA was asked at {st['asked_noaa']['at']} with the same day in hand; not again yet")
            if not mine:   # the late copy stands, and says it is late, as after a failed download (settle())
                os.replace(last, f"in/{name}.csv"); report[name] = {"ok": True, "held": True, "stale": True, "from": st["good"], "url": "last good copy", "unknown": False, "errors": [f"NASA: {why}"], **({"via": "NASA"} if theirs else {}), **hand}; return
        if ask:
            if not mine and quiet: print(f"     {name}: {why}, and no copy in hand is fresh enough; NOAA's West Coast server is the last resort")
            get(name, urls, report, known_gone=bool(st.get("unknownSince")), end=feed_end(name))
        r = report.get(name) or {}
        sent = r.get("ok") or any(not re.search("no time left|time budget|skipped", str(e.get("curl", "")) if isinstance(e, dict) else str(e)) for e in r.get("errors") or [])   # else no request went out
        if ask and quiet and sent: st["asked_noaa"] = {"at": iso(), "answered": bool(r.get("ok")), "days": sorted({m["last"][:10] for m in (mine, hand, r if r.get("ok") else None) if m})}   # whichever of them stays in hand
        if mine and not (r.get("ok") and beats(r, mine, src.ENOUGH)):
            os.replace(part, f"in/{name}.csv")
            report[name] = {"ok": True, "via": "NASA", "nasa_first": True, "url": f"NASA PO.DAAC {src.SHORT_NAME}", "unknown": False, "errors": [], **mine}; print(f"OK   {name} (NASA): {mine}")
        elif r.get("ok") and hand and hand["last"][:10] > r["last"][:10] and beats(hand, r, src.ENOUGH):   # NASA failed and NOAA is behind the copy in hand
            os.remove(f"in/{name}.csv"); report[name] = {"ok": False, "errors": [f"NASA: {why}; NOAA's newest day is {r['last'][:10]}, older than the copy in hand"]}
        elif not r.get("ok") and why: r.setdefault("errors", []).append(f"NASA: {why}")
    finally:
        if os.path.exists(part): os.remove(part)

# ---------- NOAA-21's water color from NOAA's archive on Amazon (n21_aws.py, Dec 23, 2026); on with SFC_N21_AWS=1, daily.yml's default ----------
N21_ALONE_H = 120    # as heads.py's OLD_H for the water color
N21_ALONE_SPOTS = 4500   # clear spots on the 0.0225-degree lattice, about 15% of the chart's water: big_chl.py keeps days 10% clear after its cloud edges
N21_MARGIN_S = 450   # it runs first, so this only matters if the build is somehow late already
n21_on = lambda: os.environ.get("SFC_N21_AWS", "0") == "1"
def color_from_amazon(name, urls, status, report):
    """The v_N21 feed. The newest of three whole maps, never two mixed: Amazon's, ERDDAP's (asked only when Amazon fails or its newest pass
    is over n21_aws.OLD_H old) and the last good copy while settle() would still take it (72 hours). Newest by day: a day's time moves
    when another of its files arrives. The same day goes to the fresh download."""
    part, st, last = f"in/.{name}.aws.part", status.setdefault(name, {}), f"in/{name}.last"; age, errs, mine = hours_since(st.get("good")), [], None
    ok, info = check(name, last) if os.path.exists(last) and st.get("box") == [LON0, LAT0, LON1, LAT1] and age is not None and age <= MAX_AGE_H.get(name, 72) else (False, {})
    hand = info["last"] if ok else ""
    try:
        import n21_aws
        did = n21_aws.update(part, now=NOW, budget=min(n21_aws.BUDGET_S, ndbc_limit() - N21_MARGIN_S))
        ok, info = check(name, part)
        if not ok: raise n21_aws.N21Error(f"check: {info}")
        if did["left"] and hand and st.get("src") != "Amazon" and sum(clear_spots(part).values()) < sum(clear_spots(last).values()):
            raise n21_aws.N21Error(f"the first read isn't finished ({did['left']} files left) and the copy in hand shows more")
        mine = {"ok": True, "url": "Amazon noaa-nesdis-n21-pds", **info}
        print(f"     {name}: Amazon, {did['new']} files read, {did['left']} left" + (f", skipped {did['bad']}" if did["bad"] else ""))
    except Exception as e:  # noqa: BLE001
        mine = None; errs = [f"Amazon: {str(e)[-200:]}"]; print(f"FAIL {name} (Amazon): {str(e)[-300:]}")
    if not mine or hours_since(mine["last"][:16] + "Z") > n21_aws_old(): get(name, urls, report, known_gone=bool(st.get("unknownSince")))
    r = report.get(name) or {}; src = "ERDDAP" if r.get("ok") else None
    if mine and (not src or mine["last"][:10] >= r["last"][:10]): os.replace(part, f"in/{name}.csv"); r = report[name] = mine; src = "Amazon"
    if src and hand[:10] > r["last"][:10]:   # the copy in hand is newer than anything that came
        os.remove(f"in/{name}.csv"); report[name] = {"ok": False, "errors": errs or [f"{src}'s newest pass is {r['last'][:10]}, older than the copy in hand"]}; src = None
    if src: st["src"] = src; print(f"OK   {name} ({src}): newest pass {report[name]['last']}")
    if os.path.exists(part): os.remove(part)
def clear_spots(path):
    """{time: spots with a value} of a water color CSV"""
    seen = {}
    with open(path) as f:
        for row in csv.reader(f):
            if len(row) == 5 and row[0][:2] == "20" and row[4] not in ("NaN", ""): seen[row[0]] = seen.get(row[0], 0) + 1
    return seen
def n21_aws_old():
    try: import n21_aws; return n21_aws.OLD_H
    except Exception: return 0  # noqa: BLE001
def n21_switched_off(status, name="v_N21"):
    """SFC_N21_AWS=0 after builds with it on: Amazon's last good copy goes too, so nothing of Amazon's stays in the map."""
    if (status.get(name) or {}).pop("src", None) == "Amazon" and os.path.exists(f"in/{name}.last"): os.remove(f"in/{name}.last")
def n21_alone(report):
    """The newest NOAA-21 pass that saw enough of the chart to make a map by itself, when it is recent, else None."""
    if not n21_on() or not (report.get("v_N21") or {}).get("ok"): return None
    good = [t for t, n in clear_spots("in/v_N21.csv").items() if n >= N21_ALONE_SPOTS]
    return max(good) if good and hours_since(max(good)[:16] + "Z") <= N21_ALONE_H else None

# ---------- optional, off by default: SFC_POLITE_HOLDS=1 (polite.py) ----------
def newest_times():
    """{datasetID: newest time}: one allDatasets request per host that has a once-a-day map (holds on only)."""
    out = {}
    for host in sorted({h for _, h, _ in polite.HOLD_REFRESH_MIN.values()}):
        out.update(polite.newest(host, [ds for ds, h, _ in polite.HOLD_REFRESH_MIN.values() if h == host]))
    return out

def hold(name, news, status, report):
    """True when feed `name` isn't downloaded this build (holds on, polite.hold_why) and its copy from the last run stands, as it
    is, not marked stale. False (download as usual) whenever that copy can't stand: missing, unreadable, for another chart box,
    or the last try failed. The time of the copy's download is status' `good`, so no other state is kept."""
    if not polite.holds_on() or name not in polite.HOLD_REFRESH_MIN: return False
    last, st = f"in/{name}.last", status.get(name) or {}
    if not os.path.exists(last) or st.get("box") != [LON0, LAT0, LON1, LAT1] or not st.get("good") or st.get("fails"): return False
    ok, info = check(name, last)
    if not ok: return False
    age = hours_since(st["good"])
    why = polite.hold_why(name, news.get(polite.HOLD_REFRESH_MIN[name][0]), info["last"], None if age is None else age * 60)
    if not why: return False
    os.replace(last, f"in/{name}.csv")
    report[name] = {"ok": True, "held": True, "url": "kept: " + why, **info}
    print(f"KEPT {name}: {why}"); return True

CM_VERSION = "2.5.0"   # Copernicus Marine Toolbox
def ostia(report, name="m_mur"):
    """Last resort for the gap-free blend when NASA's MUR and NOAA's Geo-Polar blend both fail: the Met Office's OSTIA from
    the E.U. Copernicus Marine Service, which doesn't depend on NOAA's servers (copernicus.py). The toolbox goes into its own
    virtualenv, so its dependencies can't disturb the model's pinned numpy and pandas. Needs the two Copernicus secrets."""
    if not (os.environ.get("COPERNICUSMARINE_SERVICE_USERNAME") and os.environ.get("COPERNICUSMARINE_SERVICE_PASSWORD")):
        print(f"SKIP {name} (Copernicus OSTIA): no Copernicus login set"); return False
    py, tmp = "/tmp/cmenv/bin/python", f"in/.{name}.part"
    try:
        if not os.path.exists(py):
            subprocess.run([sys.executable, "-m", "venv", "/tmp/cmenv"], check=True, timeout=120)
            subprocess.run([py, "-m", "pip", "install", "-q", f"copernicusmarine=={CM_VERSION}"], check=True, timeout=400)
        p = subprocess.run([py, "copernicus.py", tmp], capture_output=True, text=True, timeout=300)
        if p.stdout.strip(): print(p.stdout.strip()[-900:])
        if p.returncode != 0: raise RuntimeError((p.stderr or p.stdout).strip()[-500:])
        ok, info = check(name, tmp)
        if not ok: raise RuntimeError(f"check: {info}")
        os.replace(tmp, f"in/{name}.csv"); report[name] = {"ok": True, "url": "Copernicus Marine OSTIA", **info}
        print(f"OK   {name} (Copernicus OSTIA): {info}"); return True
    except Exception as e:  # noqa: BLE001
        report["ostia_error"] = str(e)[-500:]
        print(f"FAIL {name} (Copernicus OSTIA): {str(e)[-500:]}"); return False

def buoys(report, limit=None):
    """The m_buoy feed. As NDBC's own (SFC_NDBC_ONLY) it is read before the water color, whose many slow downloads the chart can do without."""
    if polite.ndbc_only(): report["m_buoy"] = {"ok": False, "errors": [], "unknown": False}   # Dec 24, 2026: straight from NDBC, ERDDAP isn't asked
    if polite.ndbc_only() or not get("m_buoy", buoy_urls(), report):
        try:   # ERDDAP refused or not asked: read the same buoys straight from NDBC
            import ndbc
            open("in/.m_buoy.part", "w").write(ndbc.table(EXPECT["m_buoy"], LON0, LON1, LAT0, LAT1, 8, limit=min(ndbc_limit(), limit or LIMIT_S)))
            ok, info = check("m_buoy", "in/.m_buoy.part")
            if ok: os.replace("in/.m_buoy.part", "in/m_buoy.csv"); report["m_buoy"] = {"ok": True, "url": "NDBC direct", **info}; print(f"OK   m_buoy (NDBC direct): {info}")
            else: report["m_buoy"]["errors"].append(f"NDBC direct: {info}"); print(f"FAIL m_buoy (NDBC direct): {info}")
        except Exception as e:  # noqa: BLE001
            report["m_buoy"]["errors"].append(f"NDBC direct: {str(e)[-200:]}"); print(f"FAIL m_buoy (NDBC direct): {e}")

def main():
    os.makedirs("in", exist_ok=True)
    if sys.argv[1:2] == ["--ostia-only"]:   # a manual test of the Copernicus login
        sys.exit(0 if ostia({}) else 1)
    login = {k: os.environ.pop(k) for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD") if k in os.environ}   # for l3s_nasa.py and mur_nasa.py alone: no child process gets it
    status = load_status()
    for f in os.listdir("in"):   # the last run's files (restored by the workflow's cache step) become this run's fallbacks
        if f.endswith(".csv"): os.replace(os.path.join("in", f), os.path.join("in", f[:-4] + ".last"))
        elif f == "CHL_OK" or f.endswith(".part"): os.remove(os.path.join("in", f))
    report = {"run_utc": NOW.strftime("%Y-%m-%dT%H:%MZ")}
    if len(sys.argv) > 2 and sys.argv[1] == "--local":
        src = sys.argv[2]
        for name in EXPECT:
            p = os.path.join(src, name + ".csv")
            if os.path.exists(p):
                ok, info = check(name, p)
                if ok: shutil.copy(p, f"in/{name}.csv"); report[name] = {"ok": True, "url": "local", **info}
                else: report[name] = {"ok": False, "errors": [info]}
            else: report[name] = {"ok": False, "errors": ["missing"]}
            print(name, report[name])
    else:
        force = os.environ.get("SFC_FORCE_OSTIA") == "1"   # a manual test: build a chart from OSTIA
        if polite.holds_warning(): print(polite.holds_warning())
        import nasa_files
        if nasa_files.warning(): print(nasa_files.warning())
        n21 = next(g for g in GRID if g[0] == "v_N21") if n21_on() and not force else None
        if n21: color_from_amazon(n21[0], grid_urls(*n21[1:]), status, report)   # first: slow Sentinel-3 downloads are when it is needed most
        elif not n21_on(): n21_switched_off(status)
        news = newest_times() if polite.holds_on() and not force else {}   # (off by default: no listing request)
        for g in GRID:
            if g is n21: continue                             # done above
            if not wanted(g[0]): drop(g[0], status); continue
            if report.get(g[0], {}).get("ok"): continue      # a backup entry only runs when the main one failed
            if force and g[0] != "m_l3s": continue            # test: no NOAA blend or chlorophyll, so OSTIA fills in
            if g[0] not in NASA_COPY and polite.ndbc_only() and "m_buoy" not in report: buoys(report, BUOYS_S)   # the chart's third input, before the rest
            if not force and nasa_is_first(g[0]): nasa_first(g[0], grid_urls(*g[1:]), status, report, login); continue
            if news and hold(g[0], news, status, report): continue
            get(g[0], grid_urls(*g[1:]), report, known_gone=bool((status.get(g[0]) or {}).get("unknownSince")), **({"end": feed_end(g[0])} if polite.ndbc_only() else {}))
        if force: ostia(report)   # only the Copernicus test build: the daily chart never swaps one product for another
        if "m_buoy" not in report: buoys(report)
        if os.environ.get("SFC_MUR_NASA", "0") == "1" and not force and not nasa_is_first("m_mur"): from_nasa("m_mur", status, report, login)   # first: no chart without the blend
        if os.environ.get("SFC_L3S_NASA", "0") == "1" and not force and not nasa_is_first("m_l3s"): from_nasa("m_l3s", status, report, login)
        for name in EXPECT:
            if wanted(name): settle(name, report, status)   # failed downloads fall back to their own last good copy
        json.dump(status, open(STATUS, "w"), indent=1)
        try:   # GOES-West's hourly looks for big_model.py's cloud-gap fill (goes.py, Dec 11, 2026): an extra, never fails the build
            import goes
            report["goes"] = goes.fetch_days(dead=dead_hosts(), budget=goes_budget())
        except Exception as e:  # noqa: BLE001
            report["goes"] = {"error": str(e)[-300:]}; print(f"FAIL goes: {e}")
        if baja_on() and not force: baja_map(status, report, login)
    chl = all(report.get(k, {}).get("ok") for k in ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B"))
    # No Sentinel-3 copy young enough: NOAA-21 alone, on its usual match and labeled so, when its newest pass is recent (Kyle, Dec 22,
    # 2026: "Yes, as pictured"). big_chl.py reads the word in in/CHL_OK.
    try: alone = None if chl else n21_alone(report)
    except Exception as e: alone = None; print(f"     NOAA-21 alone: {str(e)[-200:]}")  # noqa: BLE001
    if chl or alone: open("in/CHL_OK", "w").write("ok" if chl else "NOAA-21")
    report["chl_ok"] = chl
    if alone: report["chl_alone"] = {"by": "NOAA-21", "last": alone}
    core = all(report.get(k, {}).get("ok") for k in ("m_l3s", "m_mur", "m_buoy"))
    report["core_ok"] = core
    # SFC_BLEND_FALLBACK=1 (daily.yml): when the sharp map has no copy young enough (settle() above) but the blend and the buoys
    # do, the chart is built from those two alone and says so (big_model.py, heads.py). Never with a stale sharp copy, never
    # without the blend or the buoys: then the build stops as before.
    could = not core and not report.get("m_l3s", {}).get("ok") and all(report.get(k, {}).get("ok") for k in ("m_mur", "m_buoy"))
    blend_only = could and blend_switch()
    if blend_only: report["blend_only"] = True
    json.dump(report, open("fetch_report.json", "w"), indent=1)
    print("core inputs ok" if core else "SHARP MAP MISSING: building from the blend and the buoys alone (SFC_BLEND_FALLBACK)" if blend_only
          else "CORE INPUTS MISSING", "| chlorophyll", "ok" if chl else "NOAA-21 alone" if alone else "skipped")
    for line in blend_notes(blend_only, could, status.get("m_l3s", {}).get("good")): print(line, flush=True)
    sys.exit(0 if core or blend_only else 2)


# ---------- the switch and its notes (review of Dec 13, 2026: nothing told the owner when the fallback started) ----------
# SFC_BLEND_FALLBACK comes from the repository variable of the same name (daily.yml: ${{ vars.SFC_BLEND_FALLBACK || '0' }}):
# "1" on, anything else off. Unset = "0" = the build stops as it always has. BLEND_SINCE remembers when the blend charts started
# (in/ rides from build to build in the actions cache), so the first one and the first sharp build after them are called out.
BLEND_SINCE = "in/blend_since.txt"

def blend_switch():
    return os.environ.get("SFC_BLEND_FALLBACK", "0") == "1"

def blend_notes(blend_only, could, sharp_good=None, now=None):
    """The build log's lines about the fallback: a ::warning:: on every blend build; a ::notice:: (and a line in the run's summary
    page) on the first blend build and on the first sharp build after them; a ::warning:: when the switch is off and a blend chart
    could have been built; a ::warning:: when the switch holds a value other than "0", "1" or nothing."""
    now = now or dt.datetime.now(dt.timezone.utc); out, summ = [], []
    v = os.environ.get("SFC_BLEND_FALLBACK", "")
    if v not in ("", "0", "1"): out.append(f"::warning::SFC_BLEND_FALLBACK={v!r} was ignored: only \"1\" turns the blend fallback on, so it is off")
    try: since = open(BLEND_SINCE).read().strip() or None
    except OSError: since = None
    copy = f" (its last good copy is from {sharp_good})" if sharp_good else ""
    if blend_only:
        if not since:
            since = now.strftime("%Y-%m-%dT%H:%MZ")
            try: os.makedirs(os.path.dirname(BLEND_SINCE), exist_ok=True); open(BLEND_SINCE, "w").write(since)
            except OSError: pass
            msg = (f"Blend fallback started: NOAA's sharp map has no copy under {MAX_AGE_H.get('m_l3s', 72)} hours old{copy}, so this build's chart is NASA's "
                   f"blend tuned to the buoys, labeled as such in the app, with no temperature breaks. It ends by itself when the sharp map downloads again.")
            out.append(f"::notice title=Blend fallback started::{msg}"); summ.append(f"### Blend fallback started ({since})\n\n{msg}\n")
        out.append(f"::warning::No sharp map since {since}: the chart is NASA's blend tuned to the buoys (SFC_BLEND_FALLBACK){copy}")
    else:
        if since:
            msg = f"Blend fallback ended: the sharp map is back (blend charts since {since})." if not could else f"Blend fallback stopped: the switch SFC_BLEND_FALLBACK is off (blend charts since {since})."
            out.append(f"::notice title=Blend fallback ended::{msg}"); summ.append(f"### Blend fallback ended\n\n{msg}\n")
            try: os.remove(BLEND_SINCE)
            except OSError: pass
        if could:
            out.append(f"::warning::NOAA's sharp map has no copy under {MAX_AGE_H.get('m_l3s', 72)} hours old{copy}, so no chart was built. The blend fallback is off "
                       f"(repository variable SFC_BLEND_FALLBACK is {v or 'not set'}); set it to 1 to build a labeled blend chart in this case.")
    if summ and os.environ.get("GITHUB_STEP_SUMMARY"):
        try:
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f: f.write("\n".join(summ) + "\n")
        except OSError: pass
    return out

if __name__ == "__main__":
    main()
