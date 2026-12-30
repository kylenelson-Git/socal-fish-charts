"""Currents and buoys from NOAA's buoy center only (SFC_NDBC_ONLY=1; the spec's "Currents and buoys from NOAA's buoy center only: the
requirement", Dec 24, 2026). No network: a fake buoy center (its radar grids, station list and station files); any request to
coastwatch.pfeg or upwell is recorded and refused. Each script runs as its own process would: imported fresh with the switch set.
    python3 tools/test_buoy_center.py"""
import contextlib, csv, functools, shutil, datetime as dt, importlib, io, json, os, pathlib, re, struct, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "pipeline"))
work = pathlib.Path(tempfile.mkdtemp()); (work / "pipeline/in").mkdir(parents=True); (work / "web/data").mkdir(parents=True); os.chdir(work / "pipeline")
os.environ.update(SFC_REQ_LOG=str(work / "req"), SFC_DEAD_FILE=str(work / "dead"), SFC_BUOY_DIR=str(work / "buoys"), SFC_GOES="0", SFC_N21_AWS="0", SFC_BLEND_FALLBACK="0", SFC_L3S_NASA="0", SFC_MUR_NASA="0", GITHUB_REPOSITORY="o/r")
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

MET = functools.lru_cache(None)(lambda sid: met(sid, 45).splitlines()[2:])
def hourly(hh, move=lambda sid, p: p):
    """hour_HH.txt: every station's rows of that hour, a day at most back (`move` changes a row, or drops it: None)."""
    L = ["#STN    YY   MM DD hh mm WDIR WSPD GST  WVHT   DPD   APD MWD   PRES  ATMP  WTMP  DEWP  VIS PTDY  TIDE", "#txt    yr   mo dy hr mn degT m/s  m/s     m   sec   sec deg    hPa  degC  degC  degC  nmi  hPa    ft"]
    L.append(f"99999 2020 01 01 {hh:02d} 00 " + "MM " * 14)   # (a station somewhere else)
    for sid in STN:
        for ln in MET(sid)[:23]:
            p = move(sid, ln.split())
            if p and int(p[3]) == hh: L.append(" ".join([sid] + p))
    return "\n".join(L) + "\n"
def latest(rows=None):
    L = ["#STN       LAT      LON  YYYY MM DD hh mm WDIR WSPD   GST WVHT  DPD APD MWD   PRES  PTDY  ATMP  WTMP  DEWP  VIS   TIDE", "#text      deg      deg   yr mo day hr mn degT  m/s   m/s   m   sec sec degT   hPa   hPa  degC  degC  degC  nmi     ft"]
    for sid, (la, lo) in STN.items():
        p = (rows or {}).get(sid) or MET(sid)[0].split(); L.append(" ".join([sid, str(la), str(lo)] + p[:13] + ["MM"] + p[13:16] + ["MM", "MM"]))
    return "\n".join(L) + "\n"

class Net:
    """`bad(host, path)`: an HTTP code, "slow" or None; `once`: only the first time for an address. The live site answers with `live`."""
    def __init__(s, bad=lambda h, p: None, once=False, live=None, every=True, move=lambda sid, p: p, rows=None): s.every, s.move, s.rows, s.bad, s.once, s.live, s.log, s.seen, s.lock = every, move, rows, bad, once, live or {}, [], set(), threading.Lock()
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
            if "hourly2/" in p.path or "latest_obs/" in p.path:
                if not s.every: raise urllib.error.HTTPError(u, 503, "x", {}, None)
                return io.BytesIO((hourly(int(p.path[-6:-4]), s.move) if "hourly2/" in p.path else latest(s.rows)).encode())
            sid = p.path.split("/")[-1][:5]; return io.BytesIO(met(sid, 5 if "5day2" in p.path else 45).encode())
        raise AssertionError(u)
    west = lambda s: [x for x in s.log if x[0] in WEST]
    n = lambda s, part: sum(part in p + "?" + q for _, p, q in s.log)

import polite
real_sleep = time.sleep
def script(name, net, only="1", argv=(), late=0, store=False):
    """The script's main() in a fresh import, over `net`. -> (exit, what it printed, the module)"""
    os.environ["SFC_NDBC_ONLY"] = only or ""
    if only is None: del os.environ["SFC_NDBC_ONLY"]
    for f in ("dead", "req"): (work / f).unlink(missing_ok=True)
    if not store: shutil.rmtree(work / "buoys", ignore_errors=True)
    for m in (name, "ndbc", "ndbc_all", "goes"): sys.modules.pop(m, None)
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
n = Net(lambda h, p: "slow" if "46005" in p or "activestations" in p else None, once=True, every=False); c, out, _ = script("now", n); check("1c one dropped answer (a station's file, the station list): asked once more, no station lost", len(data("now.json")["stations"]) == len(STN) and n.n("46005") == 2 and n.n("activestations") == 2, (n.n("46005"), n.n("activestations"), out))
n = Net(lambda h, p: 404 if "46005" in p else None, every=False); script("now", n); check("1d a station with no file (404) isn't asked twice", n.n("46005") == 1 and len(data("now.json")["stations"]) == len(STN) - 1, n.n("46005"))
nolive(); n = Net(lambda h, p: 503, live={"now.json": good}); c, out, _ = script("now", n)
check("1e the buoy center down: the live readings stay, with their own time, and the reason is printed", c == 0 and data("now.json") == good and "503" in out and "too" not in out and not n.west(), (c, out))
n = Net(); c, out, _ = script("now", n, only="0"); check("1f switch 0: the West Coast servers first, as before", len(n.west()) == 2 and "ERDDAP failed" in out and len(data("now.json")["stations"]) == len(STN), (n.west(), out))
n = Net(); script("now", n, only=None); check("1g switch not set (a run by hand): the same", len(n.west()) == 2, n.west())

some = sorted(STN)
part_down = lambda k: (lambda h, p: 503 if p.startswith("/data/") and p.split("/")[-1][:5] in some[:k] else None)
nolive(); n = Net(part_down(5), every=False, live={"now.json": good}); c, out, _ = script("now", n); check("1h five stations' files fail: the others are published, and the log names the five", len(data("now.json")["stations"]) == len(STN) - 5 and all(x in out for x in some[:5]), out)
nolive(); n = Net(part_down(len(STN) - 6), every=False, live={"now.json": good}); c, out, _ = script("now", n); check("1i most fail: an outage. The live readings stay, not a table of the six that answered", data("now.json") == good and "stations failed" in out, (len(data("now.json")["stations"]), out))
nolive(); n = Net(lambda h, p: None if not p.startswith("/data/") else 404 if p.split("/")[-1][:5] in some[:15] else 503 if p.split("/")[-1][:5] in some[15:24] else None, every=False, live={"now.json": good}); script("now", n)
check("1i2 ... judged by the stations that have a file: 9 of 14 failing is an outage", data("now.json") == good, len(data("now.json")["stations"]))
import now as N0
check("1j reading the buoys ends in time to read the live copy (60 s at most) before the step's 420 s", N0.LIMIT_S - N0.NDBC_MARGIN_S + 60 < 420, N0.NDBC_MARGIN_S)

# ---------- the chart's buoys (fetch.py) ----------
import fetch as F0
def chart(net, only="1", keep=False, store=False):
    os.environ["SFC_NDBC_ONLY"] = only; asked = []; [sys.modules.pop(m, None) for m in ("ndbc", "ndbc_all")]; store or shutil.rmtree(work / "buoys", ignore_errors=True); urllib.request.urlopen = net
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
c, rep, st, out, asked = chart(Net()); c, rep, st, out, asked = chart(Net(part_down(len(STN) - 1), every=False), keep=True); b = rep["m_buoy"]
check("2c2 one station of them all answers: an outage on record, and the last good copy", b.get("stale") and st["m_buoy"]["fails"] == 1 and "stations failed" in st["m_buoy"]["error"] and b["stations_with_wtmp"] == len(STN), (b, st["m_buoy"]))
s = json.load(open("in/status.json")); s["m_buoy"]["good"] = F0.iso(F0.NOW - dt.timedelta(hours=25)); json.dump(s, open("in/status.json", "w"))
c, rep, st, out, asked = chart(Net(lambda h, p: 503), keep=True); check("2d after 24 hours the copy is too old, as before: the site keeps its last chart", c != 0 and not rep["m_buoy"]["ok"], (c, rep["m_buoy"]))
c, rep, st, out, asked = chart(Net(), only="0"); check("2e switch 0: ERDDAP first, then the buoy center", "m_buoy" in asked and rep["m_buoy"]["url"] == "NDBC direct", asked)

# ---------- every buoy at once (ndbc_all.py) ----------
table = lambda n: {s["id"]: s for s in data(n)["stations"]}
www = lambda n: sum(h == "www.ndbc.noaa.gov" for h, *_ in n.log); files = lambda n: sum("/5day2/" in p or "/realtime2/" in p for _, p, _ in n.log)
n = Net(every=False); script("now", n); by_file = data("now.json"); n = Net(); c, out, _ = script("now", n); d = data("now.json"); strip = lambda d: {k: v for k, v in d.items() if k not in ("built", "updated")}
check("6a no store yet: the newest readings, the hours it needs and the station list. Not one station file, and the very same readings", strip(d) == strip(by_file) and files(n) == 0 and www(n) <= 9, (www(n), files(n), out))
def aged(sec):   # the store as a run `sec` seconds ago left it
    import gzip; p = work / "buoys/store.json.gz"; s = json.load(gzip.open(p, "rt")); s["hours"] = {h: t - sec for h, t in s["hours"].items()}; s["latest"] -= sec; json.dump(s, gzip.open(p, "wt"))
aged(1500); n = Net(); c, out, _ = script("now", n, store=True); check("6b the next run: 3 files (2 in an hour's first minutes)", strip(data("now.json")) == strip(d) and www(n) in (2, 3), (www(n), n.log))
n = Net(); script("now", n, store=True); check("6c minutes later in the same build: none again", www(n) == 0 and strip(data("now.json")) == strip(d), www(n))
new = {"46005": (NOW - dt.timedelta(minutes=2)).strftime("%Y %m %d %H %M").split() + "111 7.7 9.9 2.2 12 8.0 270 1015.0 15.0 16.0 MM MM MM MM".split()}
aged(1500); n = Net(rows=new); script("now", n, store=True); check("6d a report so far only in the newest-reading file is used", table("now.json")["46005"]["time"] == (NOW - dt.timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%MZ") if "time" in table("now.json")["46005"] else "2.2" in json.dumps(table("now.json")["46005"]) or "7.2" in json.dumps(table("now.json")["46005"]), table("now.json")["46005"])
aged(1500); n = Net(lambda h, p: "slow" if "latest_obs" in p else None); script("now", n, store=True); check("6e that file down: the hours still serve, no station file", files(n) == 0 and len(data("now.json")["stations"]) == len(STN), files(n))
aged(1500); n = Net(every=False); c, out, _ = script("now", n, store=True); check("6f the hour files down: the station files, as before", files(n) == len(STN) and strip(data("now.json")) == strip(by_file), (files(n), out))
old3 = lambda sid, p: None if dt.datetime(*map(int, p[:5]), tzinfo=dt.timezone.utc) > NOW - dt.timedelta(hours=3) else p
n = Net(move=old3, rows={k: MET(k)[4].split() for k in STN}); c, out, _ = script("now", n); check("6g files that answer but have stopped: the station files", files(n) == len(STN) and "have stopped" in out, out)
(work / "buoys").mkdir(exist_ok=True); (work / "buoys/store.json.gz").write_bytes(b"junk"); n = Net(); script("now", n, store=True); check("6h a damaged store: read again", files(n) == 0 and strip(data("now.json")) == strip(d), files(n))
c, *_ = chart(Net(every=False)); byfile = open("in/m_buoy.csv").read(); n = Net(); c, rep, st, out, asked = chart(n); check("6i the chart's eight days, no store: every station's own file once, the same table", open("in/m_buoy.csv").read() == byfile and files(n) == len(STN), (files(n), out[-300:]))
aged(4000); n = Net(); c, rep, st, out, asked = chart(n, store=True); check("6j the next build: no station file, the same table", open("in/m_buoy.csv").read() == byfile and files(n) == 0 and www(n) <= 9, (files(n), www(n), out[-300:]))
late = MET("46005")[4].split(); late[5:7] = ["123", "8.8"]; gone = MET("46010")[5].split(); blank = gone[:5] + ["MM"] * 14
def edit(sid, p): return late if sid == "46005" and p[:5] == late[:5] else blank if sid == "46010" and p[:5] == gone[:5] else p
import ndbc_all as NA, ndbc as ND
def later(hours):   # the same store, `hours` from now, over the network n
    s0 = NA.load(); return NA.due(s0, NOW.timestamp() + hours * 3600, 8)
top = int(NOW.timestamp() // 3600); check("6k late reports: an hour is read hourly to 3 hours after it, once more 12 hours after, then left", all(top - 1 - k in later(1.02) for k in range(0, 2)) and top - 6 not in later(1.02) and any(top - k in later(14) for k in (2, 3, 4)), (later(1.02), later(14)))
import gzip
s = json.load(gzip.open(work / "buoys/store.json.gz", "rt")); s["hours"] = {h: t - 13 * 3600 for h, t in s["hours"].items()}; s["latest"] = 0; json.dump(s, gzip.open(work / "buoys/store.json.gz", "wt"))
n = Net(move=edit); chart(n, store=True); T = open("in/m_buoy.csv").read(); g_ = "{}-{}-{}T{}:{}:00Z".format(*gone[:5]); check("6l what NDBC corrected or blanked since is corrected or blanked here", all(",NaN," in x for x in T.splitlines() if x.startswith("46010") and g_ in x) and NA.load()["rows"]["46005"][int(dt.datetime(*map(int, late[:5]), tzinfo=dt.timezone.utc).timestamp()) // 60][:2] == ["123", "8.8"] and files(n) == 0, files(n))
s = json.load(gzip.open(work / "buoys/store.json.gz", "rt")); s["hours"] = {str(int(h) - 30): t - 30 * 3600 for h, t in s["hours"].items()}; s["from"] -= 30; s["sure"] -= 30; json.dump(s, gzip.open(work / "buoys/store.json.gz", "wt"))
n = Net(); chart(n, store=True); check("6m no run for over a day: the hours lost are read from the station files", files(n) == len(STN) and open("in/m_buoy.csv").read() == byfile, files(n))
n = Net(part_down(len(STN) - 1), every=False); chart(n); k = files(n); check("6n an outage isn't asked about twice over", k <= 2 * len(STN), k)

# a week of builds at odd times, against the truth: reports that come late, hour files that fail or stop, gaps of up to a day and a half
import random, calendar
import ndbc_all as NA, ndbc as ND   # (chart() imported them afresh)
class Sim:
    """NDBC and our builds on their own clock. truth: {station: {minute: (value, minute it arrived)}}; the files are redone at 8, 28 and 48 past."""
    def __init__(s, seed, start=calendar.timegm((2026, 12, 29, 10, 9, 0)), late=True, days=12):
        s.r = random.Random(seed); s.now = start; s.stop = []; s.bad = lambda p: None; s.log = []; s.one = set()
        s.sta = [[f"46{k:03d}", "x", 32 + k * .1, -118.0] for k in range(1, 7)] + [["46086", "x", 32.5, -118.0]]
        t0 = start // 60 - 47 * 1440; s.truth = {x[0]: {t: (f"{s.r.uniform(1, 9):.1f}", t + (s.r.choice([150, 100]) if late and s.r.random() < .03 else s.r.randint(5, 35))) for t in range(t0 + 7 * i, start // 60 + days * 1440, 30)} for i, x in enumerate(s.sta)}
        shutil.rmtree(work / "buoys", ignore_errors=True)
    def asof(s):   # when the hour files were last redone
        m = s.now // 60; g = m - (m - 8) % 20
        for a, b in s.stop:
            if a <= g < b: g = a
        return g
    def row(s, t, v): return time.strftime("%Y %m %d %H %M", time.gmtime(t * 60)).split() + ["200", v, "9.9", "1.0", "12", "8.0", "270", "1015.0", "15.0", "16.0"] + ["MM"] * 4
    def get(s, url, timeout, end=None):
        p = url.split("/data/")[-1]; s.log.append(p); why = s.bad(p)
        if why: raise RuntimeError(why)
        if "hourly2" in p:
            hh = int(p[-6:-4]); g = s.asof(); L = ["#STN    YY   MM DD hh mm WDIR WSPD GST  WVHT   DPD   APD MWD   PRES  ATMP  WTMP  DEWP  VIS PTDY  TIDE", "#"]
            L += [" ".join(["99999"] + s.row(t, "1.0")) for t in range((g - 1435) // 5 * 5, g - 4, 5) if t // 60 % 24 == hh for _ in range(9)]   # the rest of the world
            for sid, r in s.truth.items():
                L += [" ".join([sid] + s.row(t, v)) for t, (v, a) in r.items() if g - 1440 < t <= g and a <= g and t // 60 % 24 == hh]
            return "\n".join(L) + "\n"
        if "latest_obs" in p:
            L = ["#STN       LAT      LON  YYYY MM DD hh mm WDIR WSPD   GST WVHT  DPD APD MWD   PRES  PTDY  ATMP  WTMP  DEWP  VIS   TIDE", "#"]; g = s.now // 60
            for sid, r in s.truth.items():
                t = max(t for t, (v, a) in r.items() if a <= g); q = s.row(t, r[t][0]); L.append(" ".join([sid, "1", "2"] + q[:13] + ["MM"] + q[13:16] + ["MM", "MM"]))
            return "\n".join(L) + "\n"
        raise AssertionError(p)
    def own(s, st, days, deadline):
        s.log += ["own"] * len(st); g = s.now // 60 - (s.now // 60 - 8) % 20
        return [ND.Gap("503") if x[0] in s.one else [(dt.datetime.fromtimestamp(t * 60, dt.timezone.utc), dict(zip(("WD", "WSPD", "GST", "WVHT", "DPD", "MWD", "ATMP", "WTMP"), ["200", v, "9.9", "1.0", "12", "270", "15.0", "16.0"]))) for t, (v, a) in s.truth[x[0]].items() if g - days * 1440 < t and a <= g] for x in st]
    def build(s, days=8):
        """-> (readings lost that a station file would have had, station files read, whole-coast files read, error)"""
        s.log = []; ND._get_again, ND._within, ND.stations = s.get, s.own, lambda *a: [tuple(x) for x in s.sta]
        NA.time = type("T", (), {"time": staticmethod(lambda: s.now), "monotonic": time.monotonic, "strftime": time.strftime, "gmtime": time.gmtime})
        try:
            with contextlib.redirect_stdout(io.StringIO()): st, S = NA.read(days, time.monotonic() + 60, s.now)
        except Exception as e: return None, s.log.count("own"), len(s.log) - s.log.count("own"), str(e)  # noqa: BLE001
        g = s.now // 60 - (s.now // 60 - 8) % 20; s.S = S
        miss = [(k, t) for k, r in s.truth.items() for t, (v, a) in r.items() if t >= s.now // 60 - days * 1440 and a <= g and t not in S["rows"][k]]
        return miss, s.log.count("own"), len(s.log) - s.log.count("own"), None
os.environ["SFC_NDBC_ONLY"] = "1"; kept = ND._get_again, ND._within, ND.stations, NA.time
lost, own_reads, builds = [], [], 0
for seed in range(4):
    S = Sim(seed); S.build(); was = []
    while S.now < calendar.timegm((2027, 1, 7, 0, 0, 0)):
        S.now += S.r.choice([1200] * 5 + [2400, 3600, 3600, 5400, 9000]) if S.r.random() < .985 else S.r.randint(12, 38) * 3600
        x = S.r.random(); S.bad = (lambda p, h=S.r.randint(0, 23): "503" if f"hour_{h:02d}" in p else None) if x < .15 else lambda p: None
        m, o, w_, e = S.build(8 if S.r.random() < .5 else .25); builds += 1; own_reads.append(o)
        # an hour whose file fails on the first build after a gap is there on the next: a hole is what two builds in a row lack
        m, was = [x for x in m or [] if x in was], m or []
        if m: lost += [(seed, S.now // 60 - t) for k, t in m if S.now // 60 - S.truth[k][t][1] > 180]   # (there to be read for 3 hours)
check(f"6o {builds} builds at odd times over New Year, hours failing, long gaps: no hole is left", not lost and 0 < sum(map(bool, own_reads)) < builds / 5, (lost[:8], sum(map(bool, own_reads))))
S = Sim(1); S.build(); hole = []
S.stop = [(S.now // 60 + 120, S.now // 60 + 420)]; back = S.now + 420 * 60; said = 0
while S.now < back + 5 * 3600: S.now += 1200; m, o, w_, e = S.build(.25); said += bool(e); hole += [(S.now - back, len(m))] if m and S.now // 60 - min(t for _, t in m) > 180 else []
check("6p the hour files stop for 5 hours while the newest-reading file goes on: noticed (the station files take over), and no hole afterwards", said >= 10 and not hole, (said, hole[:5]))
S = Sim(2); S.build(); S.now += 1200; S.bad = lambda p: "503" if "hour_13" in p else None; o = []
for k in range(90): S.now += 1200; m, a, b, e = S.build(8); o.append((a, len([1 for _, t in m or [] if S.now // 60 - t > 240])))
check("6q one hour's file failing all day: when it can no longer be read, the station files fill the hole, once", sum(bool(a) for a, _ in o) == 1 and o[-1][1] == 0, (sum(bool(a) for a, _ in o), o[-1]))
S = Sim(3); S.one = {"46003"}; S.build(); S.now += 1200; m, a, b, e = S.build(8); S.now += 1200; S.one = set(); m2, a2, *_ = S.build(8); S.now += 1200; m3, a3, *_ = S.build(8)
check("6r one station's own file failing: only that one is asked again, until it comes", (a, a2, a3) == (1, 1, 0) and m and not m3, (a, a2, a3))
S = Sim(4, late=False); S.build(); S.now += 4000; S.build(); k = max(t for t in S.S["rows"]["46002"] if t // 60 == S.now // 3600 - 1); S.truth["46002"].pop(k); S.now += 1300 + 3600; S.build(); check("6s a reading NDBC withdraws goes here too", k not in S.S["rows"]["46002"])
S = Sim(5); S.build(); S.now += 1200; S.truth["46099"] = dict(S.truth["46001"]); S.sta.append(["46099", "x", 32, -118.0]); t_ = NA.load(); t_["list"]["at"] -= 90000; NA.save(t_, S.now); m, a, *_ = S.build(8); check("6t a new station comes with its eight days", not m and a == 8, a)
S = Sim(6); S.build(); S.now += 6 * 3600; S.build(.25); had = sum(map(len, S.S["rows"].values())); real, cut = S.get, lambda url, *a: (lambda x: x if "hourly2" not in url else "\n".join(l for l in x.splitlines() if not l.startswith("46004")) + "\n")(real(url, *a)); S.get = cut; S.now += 14 * 3600; m, *_ = S.build(.25)
check("6u' an hour file cut short doesn't take readings away", all(t in S.S["rows"]["46004"] for t, (v, a) in S.truth["46004"].items() if S.now // 60 - 1190 < t < S.now // 60 - 900), m)
t_ = NA.load(); t_["sure"] = None; NA.save(t_, S.now); S.get = real; S.now += 1200; m, a, b, e = S.build(8); check("6u'' a store that can't say what it checked is read again", e is None and not m, (e, m))
check("6u wind from a store hours old isn't used", NA.wind_rows("46086") is not None and (setattr(S, "now", S.now + 4 * 3600), NA.wind_rows("46086"))[1] is None)
ND._get_again, ND._within, ND.stations, NA.time = kept
t = time.monotonic(); hang = False
class Drip(Net):   # the station list trickles
    def __call__(s, req, *a, **k):
        if "activestations" in req.full_url: s.log.append(("www.ndbc.noaa.gov", "list", "")); real_sleep(4)
        return Net.__call__(s, req, *a, **k)
urllib.request.urlopen = Drip(); shutil.rmtree(work / "buoys", ignore_errors=True)
try:
    with contextlib.redirect_stdout(io.StringIO()): ND.table(["station"], *NA.BOX, .25, limit=2)
except TimeoutError: pass
check("6v' ... nor the station list", time.monotonic() - t < 3, time.monotonic() - t); t = time.monotonic()
try: ND.by(t + .3, lambda: real_sleep(3))
except TimeoutError: hang = time.monotonic() - t < 1
check("6v a server that trickles can't hold a download past its deadline", hang)
shutil.rmtree(work / "buoys", ignore_errors=True); (work / "buoys").mkdir(); json.dump({"v": 1, "box": list(NA.BOX), "rows": {}, "hours": {}}, gzip.open(work / "buoys/store.json.gz", "wt")); n = Net(); script("now", n, store=True); check("6w a store with parts missing is read as an empty one", len(data("now.json")["stations"]) == len(STN) and files(n) == 0)
n = Net(part_down(0), move=old3, rows={k: MET(k)[4].split() for k in STN}); chart(n); check("6x no store and the hour files stopped: each station file once, not twice", files(n) == len(STN), files(n))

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

class Clock:
    """A clock that runs only while a request hangs (its whole timeout) or a script sleeps: the worst case, in no time."""
    def __init__(s, net, hang): s.t, s.net, s.hang = 0.0, net, hang
    def __call__(s, req, data=None, timeout=None, *a, **k):
        u = req if isinstance(req, str) else req.full_url; w = s.hang(u)
        if w: s.t += timeout * w
        if w >= 1: raise TimeoutError("timed out")
        return s.net(req, data, timeout)
    def run(s, name):
        real = time.monotonic, time.sleep; time.monotonic = lambda: s.t
        try:
            os.environ["SFC_NDBC_ONLY"] = "1"; (work / "dead").unlink(missing_ok=True); sys.modules.pop(name, None); urllib.request.urlopen = s; time.sleep = lambda x: setattr(s, "t", s.t + x)
            with contextlib.redirect_stdout(io.StringIO()):
                m = importlib.import_module(name); urllib.request.urlopen = s
                if name == "forecast_currents": m.IN, m.OUT, m.WINDJSON = str(work / "pipeline/in"), str(work / "web/data/curfc.json"), str(work / "web/data/wind.json")
                try: m.main()
                except Exception:  # noqa: BLE001  (what its last lines do)
                    if name != "forecast_currents" or not m.keep_live(): raise
        finally: time.monotonic, time.sleep = real
        return s.t
slow = lambda u: .95 if "github" in u else 1 if "6km.ascii?u" in u else .95   # everything answers just in time, then the last one hangs
nolive(); t = Clock(Net(live={"currents.json": good}), slow).run("currents"); check("3i everything slow, then a hang: done inside 420 s, and the grid already read is published", t < 420 and not data("currents.json")["grids"][0].get("reused") and len(data("currents.json")["grids"]) == 2, t)

n = Net(lambda h, p: 404 if p.endswith("2km.ascii") else None, live={"currents.json": good}); script("currents", n); check("3j a 404 isn't asked twice", n.n("2km.ascii") == 1, n.n("2km.ascii"))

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

p = work / "pipeline/in/hfr_ucsdHfrW2.npz"; full = lambda r: np.isfinite(r[3]).any(1).mean()
p.unlink(missing_ok=True); k = [0]
def fifth(h, q):   # every request from the record's fifth piece on fails
    if not q.endswith("2km.dods"): return None
    k[0] += 1; return 503 if k[0] > 5 else None
n = Net(fifth); r, _ = part(rec, n); a = full(r); r, _ = part(rec, Net()); check("4d a record cut short partway: the next run reads the rest", a < .5 and full(r) > .99, (a, full(r)))

def main_(clock):
    os.environ["SFC_NDBC_ONLY"] = "1"; (work / "web/data/curfc.json").unlink(missing_ok=True); return clock.run("forecast_currents")
LIVE = {"t0h": HOUR - 3, "mark": "live"}
t = main_(Clock(Net(live={"curfc.json": LIVE}), lambda u: 0)); check("4e the whole forecast from the buoy center alone", data("curfc.json").get("grids") and len(data("curfc.json")["grids"]) == 2, t)
t = main_(Clock(Net(live={"curfc.json": LIVE}), lambda u: .95 if "github" in u else 1)); check("4f every request hangs, with the record on hand: a forecast from the record, inside 840 s", t < 840 and "grids" in data("curfc.json"), t)
for f in (work / "pipeline/in").glob("hfr_*"): f.unlink()
t = main_(Clock(Net(live={"curfc.json": LIVE}), lambda u: .95 if "github" in u else 1 if "?u" in u else .95)); check("4g no record and the data hangs: the live forecast stays, inside 890 s", t < 890 and data("curfc.json") == LIVE, t)

p.unlink(missing_ok=True); part(rec, Net()); z = dict(np.load(p)); keep = len(z["u"]) - 30; np.savez_compressed(p, **{**z, "u": z["u"][:keep], "v": z["v"][:keep]})
def two(m):   # switch 0: the buoy center lists the newest hour, then fails; the other server ends 12 hours earlier
    lat, lon, hrs, scale, fill, secs = m.ndbc_axes("hfradar_uswc_2km"); m.newest_hour = lambda ds: HOUR - 12
    m.fetch = lambda ds, la, lo, a, b, once=False: m.fetch_ndbc_("hfradar_uswc_2km", la, lo, a, b, (lat, lon, hrs, scale, fill, secs)); m.fetch_ndbc_ = m.fetch_ndbc
    def no(*a, **k): raise RuntimeError("down")
    m.fetch_ndbc = no; return rec(m)
part(two, Net(), only="0"); r, _ = part(rec, Net()); check("4h switch 0: the fresher server fails and the other ends earlier. The hours between are asked for next run", np.isfinite(r[3]).any(1).all(), [i for i, x in enumerate(np.isfinite(r[3]).any(1)[::-1]) if not x])
n = Net(lambda h, q: 404 if "realtime2" in q else None); part(wind, n); check("4i a buoy with no file (404) isn't asked twice", n.n("realtime2") == 4, n.n("realtime2"))

chart(Net()); n = Net(); w2, _ = part(wind, n); same = set(w2) == set(w) and all(np.allclose(w[k][2], w2[k][2], equal_nan=True) and np.allclose(w[k][3], w2[k][3], equal_nan=True) for k in w)
check("4j with the store, the wind needs no request, and is the same", len(n.log) == 0 and same, (n.log[:4], same))
shutil.rmtree(work / "buoys")

# ---------- the counts (polite.py) ----------
n = Net(); script("currents", n); a = sum(h == "dods.ndbc.noaa.gov" for h, *_ in n.log); c2 = Clock(Net(), lambda u: 0); c2.run("forecast_currents"); c2.net.log.clear(); c2.run("forecast_currents"); b = sum(h == "dods.ndbc.noaa.gov" for h, *_ in c2.net.log)
os.environ["SFC_NDBC_ONLY"] = "1"; sys.modules.pop("polite"); P1 = importlib.import_module("polite"); sys.modules["polite"] = polite
check("5 a healthy build, with the record on hand, and a retry or two, is inside the buoy center's budget (no false warning)", 0 < a + b + 2 <= P1.BUDGET_BUILD[P1.NDBC_DODS], (a, b))
os.environ["SFC_NDBC_ONLY"] = "0"; check("5' switch 0 is off, anything else on", not polite.ndbc_only()); os.environ["SFC_NDBC_ONLY"] = "true"; check("5'' ... so a mistyped 1 doesn't bring the West Coast servers back", polite.ndbc_only())

# ---------- the workflow ----------
Y = (ROOT / ".github/workflows/daily.yml").read_text(); line = "SFC_NDBC_ONLY: ${{ vars.SFC_NDBC_ONLY || '1' }}"
steps = [s for s in re.split(r"\n      - ", Y) if re.search(r"python3 (?:-u )?(?:fetch|currents|now|forecast_currents)\.py", s)]
check("5a daily.yml: on unless the variable says otherwise, in every step that runs these scripts", len(steps) == 3 and all(line in s for s in steps) and Y.count(line) == 3, (len(steps), Y.count(line)))
check("5b ... and not for the whole job, whose tests check both ways", "SFC_NDBC_ONLY" not in Y.split("    steps:")[1].split("- name: Build the water data")[0] and "SFC_NDBC_ONLY" not in Y.split("runs-on")[1].split("steps:")[0])
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
