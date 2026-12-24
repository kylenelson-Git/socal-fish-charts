"""Currents and buoys from NOAA's buoy center only (SFC_NDBC_ONLY=1; the spec's "Currents and buoys from NOAA's buoy center only: the
requirement", Dec 24, 2026). No network: a fake buoy center (its radar grids, station list and station files); any request to
coastwatch.pfeg or upwell is recorded and refused. Each script runs as its own process would: imported fresh with the switch set.
    python3 tools/test_buoy_center.py"""
import contextlib, csv, datetime as dt, importlib, io, json, os, pathlib, re, struct, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "pipeline"))
work = pathlib.Path(tempfile.mkdtemp()); (work / "pipeline/in").mkdir(parents=True); (work / "web/data").mkdir(parents=True); os.chdir(work / "pipeline")
os.environ.update(SFC_REQ_LOG=str(work / "req"), SFC_DEAD_FILE=str(work / "dead"), SFC_GOES="0", SFC_N21_AWS="0", SFC_BLEND_FALLBACK="0", SFC_L3S_NASA="0", SFC_MUR_NASA="0", GITHUB_REPOSITORY="o/r")
os.environ.pop("SFC_SKIP", None)
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:600]}")); fails.extend([] if ok else [name])
WEST = ("coastwatch.pfeg.noaa.gov", "upwell.pfeg.noaa.gov")
NOW = dt.datetime.now(dt.timezone.utc); HOUR = int(NOW.timestamp() // 3600) - 1

# ---------- the fake buoy center ----------
AX = {"hfradar_uswc_2km": (np.arange(32.3, 33.7, .02), np.arange(-118.8, -116.95, .02)), "hfradar_uswc_6km": (np.arange(30.2, 34.6, .06), np.arange(-120.7, -115.7, .06))}
HRS = np.arange(HOUR - 24 * 50, HOUR + 1) * 3600
def uv(nds, sel):   # packed cm/s, a smooth field, the easternmost column on land
    t, j, i = sel; T, J, I = np.meshgrid(HRS[t] / 3600, np.arange(len(AX[nds][0]))[j], np.arange(len(AX[nds][1]))[i], indexing="ij")
    u = np.rint(20 + 5 * np.sin(T / 12.42 * 2 * np.pi) + J * .1).astype(int); u[I == len(AX[nds][1]) - 1] = -32768; return u
DAS = "Attributes {\n    u {\n        Int16 _FillValue -32768;\n        Float32 scale_factor 0.01;\n    }\n}\n"
def ascii_(nds, q):
    la, lo = AX[nds]
    arr = lambda n, x: f"{n}[{len(x)}]\n" + ", ".join(str(v) for v in x) + "\n\n"
    if q == "lat,lon,time": return "Dataset {\n} x;\n" + "-" * 45 + "\n" + arr("lat", la) + arr("lon", lo) + arr("time", HRS)
    s = [slice(int(a), int(b) + 1) for a, b in re.findall(r"\[(\d+):1:(\d+)\]", q)[:3]]; g = uv(nds, s); out = "Dataset {\n} x;\n" + "-" * 45 + "\n"
    for n in "uv":
        out += f"{n}.{n}[{g.shape[0]}][{g.shape[1]}][{g.shape[2]}]\n" + "".join(f"[{a}][{b}], " + ", ".join(map(str, g[a, b])) + "\n" for a in range(g.shape[0]) for b in range(g.shape[1])) + "\n"
        out += arr(f"{n}.time", HRS[s[0]]) + arr(f"{n}.lat", la[s[1]]) + arr(f"{n}.lon", lo[s[2]])
    return out
def dods(nds, q):
    la, lo = AX[nds]; head, body = [], b""
    def add(typ, name, dims, x):
        nonlocal body
        head.append(f"{typ} {name}" + "".join(f"[{d} = {n}]" for d, n in dims) + ";"); x = np.asarray(x); body += struct.pack(">II", x.size, x.size) + x.astype({"Int16": ">i4", "Int32": ">i4", "Float64": ">f8"}[typ]).tobytes()
    if q == "lat,lon,time": add("Float64", "lat", [("lat", len(la))], la); add("Float64", "lon", [("lon", len(lo))], lo); add("Int32", "time", [("time", len(HRS))], HRS)
    else:
        s = [slice(int(a), int(b) + 1) for a, b in re.findall(r"\[(\d+):1:(\d+)\]", q)[:3]]; g = uv(nds, s)
        for n in "uv":
            add("Int16", n, list(zip(("time", "lat", "lon"), g.shape)), g.ravel()); add("Int32", "time", [("time", g.shape[0])], HRS[s[0]]); add("Float64", "lat", [("lat", g.shape[1])], la[s[1]]); add("Float64", "lon", [("lon", g.shape[2])], lo[s[2]])
    return ("Dataset {\n" + "\n".join(head) + "\n} x;\nData:\n").encode() + body
STN = {**{f"46{k:03d}": (32.0 + k * .05, -118.5 + k * .02) for k in range(1, 27)}, "46086": (32.49, -118.03), "46025": (33.75, -119.05), "46047": (32.43, -119.53), "46069": (33.67, -120.2)}
def met(sid, days):
    L = ["#YY  MM DD hh mm WDIR WSPD GST  WVHT   DPD   APD MWD   PRES  ATMP  WTMP  DEWP  VIS PTDY  TIDE", "#yr  mo dy hr mn degT m/s  m/s     m   sec   sec degT   hPa  degC  degC  degC  nmi  hPa    ft"]
    for h in range(int(days * 24)):
        t = NOW - dt.timedelta(hours=h, minutes=10); L.append(f"{t:%Y %m %d %H %M} {200 + h % 40} {4 + h % 5}.{h % 7} 9.9 1.{h % 9} 12 8.0 270 1015.0 15.{h % 4} 16.{h % 3} MM MM MM MM")
    return "\n".join(L) + "\n"

class Net:
    """`bad(host, path)`: an HTTP code, "slow" or None; `once`: only the first time for an address. The live site answers with `live`."""
    def __init__(s, bad=lambda h, p: None, once=False, live=None): s.bad, s.once, s.live, s.log, s.seen, s.lock = bad, once, live or {}, [], set(), threading.Lock()
    def __call__(s, req, data=None, timeout=None, *a, **k):
        u = req if isinstance(req, str) else req.full_url; p = urllib.parse.urlsplit(u); h, q = p.hostname, urllib.parse.unquote(p.query)
        with s.lock: s.log.append((h, p.path, q)); first = u not in s.seen; s.seen.add(u)
        if h == "o.github.io":
            n = p.path.split("/")[-1]
            if n in s.live: return io.BytesIO(json.dumps(s.live[n]).encode())
            raise urllib.error.HTTPError(u, 404, "x", {}, None)
        if h in WEST: raise urllib.error.HTTPError(u, 403, "x", {}, None)
        b = s.bad(h, p.path)
        if b and (first or not s.once): raise TimeoutError("timed out") if b == "slow" else urllib.error.HTTPError(u, b, "x", {}, None)
        if h == "dods.ndbc.noaa.gov":
            nds, kind = p.path.split("/")[-1].rsplit(".", 1); return io.BytesIO(DAS.encode() if kind == "das" else ascii_(nds, q).encode() if kind == "ascii" else dods(nds, q))
        if h == "www.ndbc.noaa.gov":
            if p.path.endswith("activestations.xml"): return io.BytesIO(("<stations>" + "".join(f'<station id="{k.lower()}" lat="{a}" lon="{o}" name="Buoy {k}" type="buoy"/>' for k, (a, o) in STN.items()) + "</stations>").encode())
            sid = p.path.split("/")[-1][:5]; return io.BytesIO(met(sid, 5 if "5day2" in p.path else 45).encode())
        raise AssertionError(u)
    west = lambda s: [x for x in s.log if x[0] in WEST]
    n = lambda s, part: sum(part in p + "?" + q for _, p, q in s.log)

import polite
real_sleep = time.sleep
def script(name, net, only="1", argv=(), late=0):
    """The script's main() in a fresh import, over `net`. -> (exit, what it printed, the module)"""
    os.environ["SFC_NDBC_ONLY"] = only or ""
    if only is None: del os.environ["SFC_NDBC_ONLY"]
    for f in ("dead", "req"): (work / f).unlink(missing_ok=True)
    for m in (name, "ndbc", "goes"): sys.modules.pop(m, None)
    urllib.request.urlopen = net; time.sleep = lambda s: real_sleep(min(s, .01)); out = io.StringIO(); code = 0; m = None
    try:
        with contextlib.redirect_stdout(out):
            m = importlib.import_module(name); urllib.request.urlopen = net   # (polite.install() may have wrapped it)
            if name == "forecast_currents": m.IN, m.OUT, m.WINDJSON = str(work / "pipeline/in"), str(work / "web/data/curfc.json"), str(work / "web/data/wind.json")
            if late: m.T_START -= late
            sys.argv = [name + ".py", *argv]; m.main()
    except SystemExit as e: code = e.code or 0
    finally: time.sleep = real_sleep
    return code, out.getvalue(), m
data = lambda n: json.load(open(work / "web/data" / n))
nolive = lambda: [(work / "web/data" / n).unlink(missing_ok=True) for n in ("now.json", "currents.json")]

# ---------- the buoys now (now.py) ----------
n = Net(); c, out, _ = script("now", n); d = data("now.json")
check("1a now.py: every station, no request to the West Coast servers", c == 0 and len(d["stations"]) == len(STN) and not n.west(), (c, len(d["stations"]), n.west(), out))
check("1b the source line names what was used, and no failure is claimed", d["source"] == "NOAA NDBC, Scripps CDIP and NOS stations" and "failed" not in out, (d["source"], out))
good = d
n = Net(lambda h, p: "slow" if "46005" in p or "activestations" in p else None, once=True); c, out, _ = script("now", n); check("1c one dropped answer (a station's file, the station list): asked once more, no station lost", len(data("now.json")["stations"]) == len(STN) and n.n("46005") == 2 and n.n("activestations") == 2, (n.n("46005"), n.n("activestations"), out))
n = Net(lambda h, p: 404 if "46005" in p else None); script("now", n); check("1d a station with no file (404) isn't asked twice", n.n("46005") == 1 and len(data("now.json")["stations"]) == len(STN) - 1, n.n("46005"))
nolive(); n = Net(lambda h, p: 503, live={"now.json": good}); c, out, _ = script("now", n)
check("1e the buoy center down: the live readings stay, with their own time, and the reason is printed", c == 0 and data("now.json") == good and "503" in out and "too" not in out and not n.west(), (c, out))
n = Net(); c, out, _ = script("now", n, only="0"); check("1f switch 0: the West Coast servers first, as before", len(n.west()) == 2 and "ERDDAP failed" in out and len(data("now.json")["stations"]) == len(STN), (n.west(), out))
n = Net(); script("now", n, only=None); check("1g switch not set (a run by hand): the same", len(n.west()) == 2, n.west())

# ---------- the chart's buoys (fetch.py) ----------
import fetch as F0
def chart(net, only="1", keep=False):
    os.environ["SFC_NDBC_ONLY"] = only; asked = []; sys.modules.pop("ndbc", None); urllib.request.urlopen = net
    if not keep: [p.unlink() for p in pathlib.Path("in").glob("*") if p.is_file()]
    def get(name, urls, report, **k):
        asked.append(name); L = list(urls); h = F0.EXPECT[name]
        if name == "m_buoy": report[name] = {"ok": False, "errors": [{"url": L[0], "curl": "curl: (22) error: 403", "unknown": False}], "unknown": False}; return False
        with open(f"in/{name}.csv", "w") as f:
            f.write(",".join(h) + "\n" + "," * (len(h) - 1) + "\n" + "".join(",".join((NOW - dt.timedelta(hours=k)).strftime("%Y-%m-%dT%H:00:00Z") if c == "time" else "1" for c in h) + "\n" for k in range(120)))
        ok, info = F0.check(name, f"in/{name}.csv"); report[name] = {"ok": ok, "url": "NOAA", **info}; return ok
    F0.get = get; F0.T_START = time.monotonic(); sys.argv = ["fetch.py"]; out = io.StringIO(); code = 0; time.sleep = lambda s: real_sleep(min(s, .01))
    try:
        with contextlib.redirect_stdout(out): F0.main()
    except SystemExit as e: code = e.code or 0
    finally: time.sleep = real_sleep
    return code, json.load(open("fetch_report.json")), json.load(open("in/status.json")), out.getvalue(), asked
c, rep, st, out, asked = chart(Net()); b = rep["m_buoy"]
check("2a fetch.py: the buoys come from the buoy center, ERDDAP's address is never tried", c == 0 and b["ok"] and b["url"] == "NDBC direct" and b["stations_with_wtmp"] == len(STN) and "m_buoy" not in asked, (c, b, asked))
rows = list(csv.reader(open("in/m_buoy.csv"))); check("2b the same columns, Celsius, eight days", rows[0] == F0.EXPECT["m_buoy"] and len({r[3][:10] for r in rows[2:]}) in (8, 9) and rows[2][4].startswith("16."), rows[:3])
c, rep, st, out, asked = chart(Net(lambda h, p: 503), keep=True); b = rep["m_buoy"]
check("2c the buoy center down: the last good copy, and why is on record", c == 0 and b.get("stale") and "503" in st["m_buoy"]["error"] and st["m_buoy"]["fails"] == 1, (c, b, st["m_buoy"]))
s = json.load(open("in/status.json")); s["m_buoy"]["good"] = F0.iso(F0.NOW - dt.timedelta(hours=25)); json.dump(s, open("in/status.json", "w"))
c, rep, st, out, asked = chart(Net(lambda h, p: 503), keep=True); check("2d after 24 hours the copy is too old, as before: the site keeps its last chart", c != 0 and not rep["m_buoy"]["ok"], (c, rep["m_buoy"]))
c, rep, st, out, asked = chart(Net(), only="0"); check("2e switch 0: ERDDAP first, then the buoy center", "m_buoy" in asked and rep["m_buoy"]["url"] == "NDBC direct", asked)

# ---------- the currents now (currents.py) ----------
n = Net(); c, out, _ = script("currents", n); d = data("currents.json")
check("3a currents.py: both grids from the buoy center, its newest hour, nothing asked of the West Coast servers", c == 0 and [g["name"] for g in d["grids"]] == ["2 km", "6 km"] and all(g["src"] == "dods.ndbc.noaa.gov" and g["nowEnd"] == dt.datetime.fromtimestamp(HOUR * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ") and g["cellsNow"] > 1000 for g in d["grids"]) and not n.west(), (out, n.west()))
check("3b the credit names the server used", d["source"].endswith("via NOAA NDBC THREDDS"), d["source"]); good = d
n = Net(lambda h, p: "slow" if p.endswith("2km.ascii") else None, once=True); c, out, _ = script("currents", n); check("3c dropped answers: one more try each, both grids fresh", all(not g.get("reused") for g in data("currents.json")["grids"]) and "one more try" in out and n.n("2km.ascii") == 4, (n.n("2km.ascii"), out))
nolive(); n = Net(lambda h, p: 503, live={"currents.json": good}); c, out, _ = script("currents", n); d = data("currents.json")
check("3d the buoy center down: the live grids stay, marked, with their own hours", c == 0 and all(g["reused"] and g["nowEnd"] == o["nowEnd"] for g, o in zip(d["grids"], good["grids"])) and not n.west(), (c, out))
check("3e ... after two tries in all, not two for each grid", sum(h == "dods.ndbc.noaa.gov" for h, *_ in n.log) == 2, n.log)
n = Net(lambda h, p: "slow", live={"currents.json": good}); c, out, _ = script("currents", n, late=230); check("3f late in its time limit there's no second try", sum(h == "dods.ndbc.noaa.gov" for h, *_ in n.log) == 1, n.log)
n = Net(); c, out, m = script("currents", n, only="0"); check("3g switch 0: the West Coast servers are asked first, as before", {h for h, *_ in n.west()} == set(WEST) and len(m.SERVERS) == 2, n.west())
n = Net(lambda h, p: "slow" if h == "dods.ndbc.noaa.gov" else None, live={"currents.json": good}); script("currents", n, only="0"); check("3h ... and one try, as before", sum(h == "dods.ndbc.noaa.gov" for h, *_ in n.log) == 1, n.log)

# ---------- the forecast's radar record and buoy wind (forecast_currents.py) ----------
os.environ["SFC_NDBC_ONLY"] = "1"
def part(fn, net, only="1"):
    os.environ["SFC_NDBC_ONLY"] = only; sys.modules.pop("forecast_currents", None); urllib.request.urlopen = net; time.sleep = lambda s: real_sleep(min(s, .01)); out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out): m = importlib.import_module("forecast_currents"); m.IN = str(work / "pipeline/in"); urllib.request.urlopen = net; r = fn(m)
    finally: time.sleep = real_sleep
    return r, out.getvalue()
rec = lambda m: m.record("ucsdHfrW2", (32.40, 33.62), (-118.70, -117.05), HOUR + 1)
n = Net(); r, out = part(rec, n); check("4a the forecast's radar record: from the buoy center, to its newest hour", r[0] + len(r[3]) - 1 == HOUR and np.isfinite(r[3][-24:]).mean() > .9 and not n.west(), (out, n.west()))
wind = lambda m: m.buoy_wind(HOUR - 45 * 24, 45 * 24 + 1)
n = Net(); w, out = part(wind, n); check("4b the four offshore buoys' wind: from their own files, 30 days and more", set(w) == {"46086", "46025", "46047", "46069"} and all(np.isfinite(x[2]).sum() > 30 * 24 for x in w.values()) and not n.west(), (list(w), out, n.west()))
n = Net(); part(wind, n, only="0"); check("4c switch 0: CoastWatch's copy first, as before", len(n.west()) >= 1, n.west())

# ---------- the workflow ----------
Y = (ROOT / ".github/workflows/daily.yml").read_text(); line = "SFC_NDBC_ONLY: ${{ vars.SFC_NDBC_ONLY || '1' }}"
steps = [s for s in re.split(r"\n      - ", Y) if re.search(r"python3 (?:-u )?(?:fetch|currents|now|forecast_currents)\.py", s)]
check("5a daily.yml: on unless the variable says otherwise, in every step that runs these scripts", len(steps) == 3 and all(line in s for s in steps) and Y.count(line) == 3, (len(steps), Y.count(line)))
check("5b ... and not for the whole job, whose tests check both ways", "SFC_NDBC_ONLY" not in Y.split("    steps:")[1].split("- name: Build the water data")[0] and "SFC_NDBC_ONLY" not in Y.split("runs-on")[1].split("steps:")[0])
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
