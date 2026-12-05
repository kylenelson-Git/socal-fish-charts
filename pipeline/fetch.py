"""Download the chart's NOAA inputs from ERDDAP into in/.

Writes in/m_l3s.csv, in/m_mur.csv, in/m_buoy.csv (required) and in/m_S3A.csv, in/m_S3B.csv,
in/olci_S3A.csv, in/olci_S3B.csv (chlorophyll, optional; in/CHL_OK is written only when all four are good).
Every request is tried on each listed server, with both latitude orders and two time forms, until one works.
fetch_report.json records the URL, rows and dates of each file. Exit code 0 = temperature + buoy inputs good.
If NASA's MUR and NOAA's Geo-Polar blend both fail, the blend comes from the Met Office's OSTIA via E.U. Copernicus Marine
(copernicus.py; needs the COPERNICUSMARINE_SERVICE_USERNAME / _PASSWORD secrets).
Usage: python3 fetch.py            (download)
       python3 fetch.py --local DIR (copy already-downloaded files from DIR instead, for testing)
       python3 fetch.py --ostia-only (just download OSTIA into in/m_mur.csv: the weekly Copernicus login check)
       SFC_FORCE_OSTIA=1 python3 fetch.py (skip NOAA's blends and chlorophyll so the chart is built from OSTIA: a test)
"""
import csv, datetime as dt, json, os, re, shutil, subprocess, sys, urllib.parse
from big_cfg import LON0, LAT0, LON1, LAT1      # the chart box; every download below follows it

SRV = {"cw": "https://coastwatch.noaa.gov/erddap", "pfeg": "https://coastwatch.pfeg.noaa.gov/erddap",
       "upwell": "https://upwell.pfeg.noaa.gov/erddap"}
NOW = dt.datetime.now(dt.timezone.utc)
day = lambda n: (NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d")

def enc(q):
    for a, b in (("[", "%5B"), ("]", "%5D"), ("(", "%28"), (")", "%29"), (">", "%3E"), ("<", "%3C"), (" ", "%20")):
        q = q.replace(a, b)
    return q

# griddap: (out name, dataset id, servers, variables, time hour, days back, other dims [(hi, stride, lo) per lat; lon], has altitude)
GRID = [
    ("m_l3s", "noaacwLEOACSPOSSTL3SnrtCDaily", ["cw", "pfeg"], ["sea_surface_temperature", "quality_level"], "12:00:00", 6,
     (LAT1 + 0.01, 1, LAT0 - 0.01), (LON0 - 0.01, 1, LON1 + 0.01), False, True),
    ("m_mur", "jplMURSST41", ["pfeg", "upwell"], ["analysed_sst"], "09:00:00", 6,
     (LAT1, 2, LAT0), (LON0, 2, LON1), False, True),
    # backup blend if the pfeg/upwell servers refuse the runner: NOAA Geo-Polar Blended SST (5 km), same columns
    ("m_mur", "noaacwBLENDEDsstDNDaily", ["cw"], ["analysed_sst"], "12:00:00", 6,
     (LAT1 + 0.03, 1, LAT0 - 0.05), (LON0 - 0.05, 1, LON1 + 0.05), False, True),
    ("m_S3A", "noaacwS3AOLCIchlaSectorDIDaily", ["cw", "pfeg"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (LON0 + 0.00125, 8, LON1 + 0.00125), True, False),
    ("m_S3B", "noaacwS3BOLCIchlaSectorDIDaily", ["cw", "pfeg"], ["chlor_a"], None, 16,
     (LAT1 - 0.00125, 8, LAT0 - 0.00125), (LON0 + 0.00125, 8, LON1 + 0.00125), True, False),
    ("olci_S3A", "noaacwS3AOLCIchlaSectorDIDaily", ["cw", "pfeg"], ["chlor_a"], None, 16,
     (33.55875, 4, 32.99875), (-118.15125, 4, -117.25125), True, False),
    ("olci_S3B", "noaacwS3BOLCIchlaSectorDIDaily", ["cw", "pfeg"], ["chlor_a"], None, 16,
     (33.55875, 4, 32.99875), (-118.15125, 4, -117.25125), True, False),
]
EXPECT = {"m_l3s": ["time", "latitude", "longitude", "sea_surface_temperature", "quality_level"],
          "m_mur": ["time", "latitude", "longitude", "analysed_sst"],
          "m_buoy": ["station", "longitude", "latitude", "time", "WTMP", "station_name"]}
for k in ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B"): EXPECT[k] = ["time", "altitude", "latitude", "longitude", "chlor_a"]
MIN_TIMES = {"m_l3s": 3, "m_mur": 3, "m_buoy": 100, "m_S3A": 1, "m_S3B": 1, "olci_S3A": 1, "olci_S3B": 1}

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
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if len(rows) < 3: return False, "no data rows"
    hdr = rows[0]
    if hdr != EXPECT[name]: return False, f"unexpected columns {hdr}"
    ti = hdr.index("time"); times = sorted({r[ti] for r in rows[2:] if len(r) > ti})
    if len(times) < MIN_TIMES[name]: return False, f"only {len(times)} time steps"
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
def dead_hosts():
    try: return set(open(DEAD_FILE).read().split())
    except OSError: return set()

def get(name, urls, report):
    tmp = f"in/.{name}.part"; errs = []; t0 = dt.datetime.now().timestamp()
    for u in urls:
        host = urllib.parse.urlsplit(u).hostname
        if host in dead_hosts(): errs.append({"url": u, "curl": f"{host} failed earlier this run; skipped"}); continue
        left = BUDGET - (dt.datetime.now().timestamp() - t0)
        if left < 20: errs.append({"url": u, "curl": "time budget used up"}); break
        if os.path.exists(tmp): os.remove(tmp)   # so a stalled try is seen as zero bytes, not the last try's leftovers
        # --retry-max-time 30: a quick hiccup (503) gets one more try, a 150-second stall doesn't
        p = subprocess.run(["curl", "-sS", "-L", "--fail-with-body", "--connect-timeout", "20", "-m", str(int(min(150, left))), "--retry", "1", "--retry-delay", "3",
                            "--retry-max-time", "30", "-o", tmp, u], capture_output=True, text=True)
        if p.returncode != 0:
            body = open(tmp, errors="replace").read(300) if os.path.exists(tmp) else ""
            errs.append({"url": u, "curl": p.stderr.strip()[-300:], "body": body.replace("\n", " ")})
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
    report[name] = {"ok": False, "errors": errs[-4:]}
    print(f"FAIL {name}: {json.dumps(errs[-2:])[:900]}")
    return False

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

def main():
    os.makedirs("in", exist_ok=True)
    if sys.argv[1:2] == ["--ostia-only"]:   # the weekly login check (copernicus-check.yml)
        sys.exit(0 if ostia({}) else 1)
    for f in os.listdir("in"):
        if f.endswith(".csv") or f == "CHL_OK": os.remove(os.path.join("in", f))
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
        force = os.environ.get("SFC_FORCE_OSTIA") == "1"   # copernicus-check.yml: build a test chart from OSTIA
        for g in GRID:
            if report.get(g[0], {}).get("ok"): continue      # a backup entry only runs when the main one failed
            if force and g[0] != "m_l3s": continue            # test: no NOAA blend or chlorophyll, so OSTIA fills in
            get(g[0], grid_urls(*g[1:]), report)
        if not report.get("m_mur", {}).get("ok"): ostia(report)   # NASA's and NOAA's blends both failed: Europe's
        if not get("m_buoy", buoy_urls(), report):
            try:   # ERDDAP refused: read the same buoys straight from NDBC
                import ndbc
                open("in/.m_buoy.part", "w").write(ndbc.table(EXPECT["m_buoy"], LON0, LON1, LAT0, LAT1, 8))
                ok, info = check("m_buoy", "in/.m_buoy.part")
                if ok: os.replace("in/.m_buoy.part", "in/m_buoy.csv"); report["m_buoy"] = {"ok": True, "url": "NDBC direct", **info}; print(f"OK   m_buoy (NDBC direct): {info}")
                else: print(f"FAIL m_buoy (NDBC direct): {info}")
            except Exception as e:  # noqa: BLE001
                print(f"FAIL m_buoy (NDBC direct): {e}")
    chl = all(report.get(k, {}).get("ok") for k in ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B"))
    if chl: open("in/CHL_OK", "w").write("ok")
    report["chl_ok"] = chl
    core = all(report.get(k, {}).get("ok") for k in ("m_l3s", "m_mur", "m_buoy"))
    report["core_ok"] = core
    json.dump(report, open("fetch_report.json", "w"), indent=1)
    print("core inputs ok" if core else "CORE INPUTS MISSING", "| chlorophyll", "ok" if chl else "skipped")
    sys.exit(0 if core else 2)

if __name__ == "__main__":
    main()
