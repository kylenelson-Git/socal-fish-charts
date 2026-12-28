"""NOAA-21's water color from NOAA's archive on Amazon (pipeline/n21_aws.py, Dec 23, 2026), and NOAA-21 alone when Sentinel-3 has no copy
young enough. No network: a small local server stands in for the archive, with made-up files.
- one map a day on ERDDAP's lattice, passing fetch.py's own check; one pass's files joined; each file read once; a re-posted file replaces
  the old one, and until it can be read the old one stays
- a damaged file, the wrong satellite or units, impossible values, an ignored range or a slow server never give a wrong map
- fetch.py: Amazon whole or ERDDAP whole; an Amazon failure never brings back an older map than the copy in hand
- NOAA-21 alone only when Sentinel-3 is missing and NOAA-21 is recent; every day says "estimated calibration" and nothing credits Sentinel-3

    python3 tools/test_n21_aws.py [http://127.0.0.1:8796/]   (the app part needs the site served there; the gate does it)
"""
import datetime as dt, http.server, io, json, math, os, pathlib, pickle, re, shutil, subprocess, sys, tempfile, threading, time, urllib.parse
import numpy as np, h5py
ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"; sys.path.insert(0, str(PIPE))
BASE = sys.argv[1] if len(sys.argv) > 1 else None; sys.argv = sys.argv[:1]
TMP = pathlib.Path(tempfile.mkdtemp(prefix="scb-n21-"))
os.environ.update(SFC_REQ_LOG=str(TMP / "req.log"), SFC_DEAD_FILE=str(TMP / "dead.txt")); os.environ.pop("SFC_N21_AWS", None)
import fetch, heads, n21_aws as N
# The build's own lines are shown indented: "FAIL v_N21" from it is what a check here caused on purpose, and run_gate.py reads a
# line that starts with FAIL as a failed test.
fetch.print = lambda *a, **k: print("   ", *a, **k)
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:600]}"), flush=True)
    if not ok: fails.append(name)

# ---------- the stand-in archive ----------
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
LA, LO = np.arange(34.7, 30.1, -0.01), np.arange(-120.9, -115.5, 0.01)
def made(value=0.2, lat=(0, 90), lon=(-180, 0), platform="NOAA-21", units="mg m^-3", foot=True):
    """a file whose water reads `value` inside lat/lon and is unseen (-999) elsewhere"""
    b = io.BytesIO(); la2, lo2 = np.meshgrid(LA, LO, indexing="ij"); seen = (la2 >= lat[0]) & (la2 <= lat[1]) & (lo2 >= lon[0]) & (lo2 <= lon[1])
    with h5py.File(b, "w") as h:
        h.attrs["platform"] = platform; h["latitude"] = la2.astype("f4"); h["longitude"] = lo2.astype("f4")
        d = h.create_dataset("chlor_a", data=np.where(seen, value, -999.0).astype("f4")[None, None], chunks=(1, 1, 230, 270), compression="gzip"); d.attrs["units"] = units
        h.create_dataset("footmask_chlora", data=np.full((1, 1, len(LA), len(LO)), 1 if foot else 0, "i1"), compression="gzip")
    return b.getvalue()
def key(t, posted=None):
    p = posted or t + dt.timedelta(hours=10); e = t + dt.timedelta(seconds=85)
    return f"{N.PREFIX}{t:%Y/%m/%d}/OC-WC05-VU750-CHLORA-GRN_v1r61_n21_s{t:%Y%m%d%H%M%S}0_e{e:%Y%m%d%H%M%S}0_c{p:%Y%m%d%H%M%S}0.nc"
STORE, HITS, MODE = {}, [], {"list": 200, "range": True, "sleep": 0, "file": 206, "trickle": False}
class Archive(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send(self, code, body):
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); k = urllib.parse.unquote(u.path.lstrip("/")); HITS.append((k, self.headers.get("User-Agent", "")))
        try:
            if not k:
                if MODE["list"] != 200: return self.send(MODE["list"], b"no")
                if MODE["trickle"]:
                    self.send_response(200); self.send_header("Content-Length", "60"); self.end_headers()
                    for _ in range(60): self.wfile.write(b"<"); self.wfile.flush(); time.sleep(0.5)
                    return
                q = dict(urllib.parse.parse_qsl(u.query)); ks = sorted(x for x in STORE if x.startswith(q["prefix"]) and x > q.get("start-after", ""))
                return self.send(200, ("<ListBucketResult>" + "".join(f"<Contents><Key>{x}</Key><LastModified>z</LastModified><Size>{len(STORE[x])}</Size></Contents>" for x in ks) + "</ListBucketResult>").encode())
            time.sleep(MODE["sleep"]); r = re.match(r"bytes=(\d+)-(\d+)", self.headers.get("Range", "")); b = STORE[k]
            if MODE["file"] != 206: return self.send(MODE["file"], b"busy")
            if not r or not MODE["range"]: return self.send(200, b)
            self.send(206, b[int(r[1]):int(r[2]) + 1])
        except (BrokenPipeError, ConnectionError, KeyError): pass   # (KeyError: a late request from the slow test)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Archive); threading.Thread(target=srv.serve_forever, daemon=True).start()
HOST = f"http://127.0.0.1:{srv.server_port}/"; N.HOST = HOST
def run(folder, budget=60):
    HITS.clear(); dest = str(TMP / "out.csv")
    if os.path.exists(dest): os.remove(dest)
    try: return N.update(dest, str(TMP / folder), now=NOW, budget=budget, host=HOST), dest
    except N.N21Error as e: return str(e), dest
def read(dest):
    """{day: {(lat, lon): value}} of the seen spots"""
    out = {}
    for l in open(dest).read().splitlines()[2:]:
        t, _, la, lo, c = l.split(",")
        out.setdefault(t, {})
        if c != "NaN": out[t][(float(la), float(lo))] = float(c)
    return out
files_read = lambda: {k for k, _ in HITS if k}
noon = lambda n: (NOW - dt.timedelta(days=n)).replace(hour=0, minute=0, second=0) + dt.timedelta(hours=21)   # 1 PM Pacific, n days ago
D1, D2 = noon(2), noon(3)

# ---------- 1. a good archive ----------
STORE.update({key(D1): made(0.2, lat=(32.4, 90)), key(D1 + dt.timedelta(seconds=86)): made(0.3, lat=(0, 32.4)),   # one pass, two files
              key(D1 + dt.timedelta(minutes=101)): made(0.9, lon=(-117, 0)),                                        # a later pass, the east only
              key(D1 - dt.timedelta(minutes=101)): made(foot=False), key(D2): made(0.5, lat=(32, 33))})
did, dest = run("a")
check("the archive is read", isinstance(did, dict) and did["new"] == 5 and did["days"] == 2 and not did["left"] and not did["bad"], did)
shutil.copy(dest, TMP / "in_v.csv"); ok, info = fetch.check("v_N21", dest)
check("fetch.py's own check accepts it", ok and info["rows"] == 2 * len(N.LATS) * len(N.LONS) and info["last"] == f"{D1:%Y-%m-%dT%H:%M:%SZ}", info)
m = read(dest)[f"{D1:%Y-%m-%dT%H:%M:%SZ}"]
check("one pass's two files join, and the fuller pass wins where two saw a spot", {v for (a, o), v in m.items() if a > 32.42} == {0.2} and {v for (a, o), v in m.items() if a < 32.38} == {0.3}, set(m.values()))
check("a spot not seen stays empty", all(31.98 <= a <= 33.02 for a, o in read(dest)[f"{D2:%Y-%m-%dT%H:%M:%SZ}"]))
g = [x for x in fetch.GRID if x[0] == "v_N21"][0]
check("the lattice is the one ERDDAP is asked for", (N.LATS[0], N.LONS[0]) == (g[6][0], g[7][0]) and abs(N.LATS[-1] - g[6][2]) < N.STEP and abs(N.LONS[-1] - g[7][2]) < N.STEP and max(np.diff(N.LONS)) < 0.0226, (g[6], g[7]))
check("every request says who we are", HITS and all("support@saltwaterdashboard.com" in ua for _, ua in HITS), HITS[:2])
did, _ = run("a")
check("the next build asks once and reads nothing again", isinstance(did, dict) and did["new"] == 0 and len(HITS) == 1, (did, len(HITS)))

# ---------- 2. re-posted, damaged and wrong files ----------
STORE[key(D2, D2 + dt.timedelta(hours=20))] = made(0.6, lat=(32, 33)); did, _ = run("a")
check("a re-posted file replaces the old one, alone", isinstance(did, dict) and did["new"] == 1 and len(files_read()) == 1 and set(read(dest)[f"{D2:%Y-%m-%dT%H:%M:%SZ}"].values()) == {0.6}, did)
k3 = key(D2, D2 + dt.timedelta(hours=22)); STORE[k3] = made(0.7)[:9000]; did, _ = run("a")
check("a re-posted file that won't read: the one in hand stays", isinstance(did, dict) and did["left"] == 1 and did["bad"] and set(read(dest)[f"{D2:%Y-%m-%dT%H:%M:%SZ}"].values()) == {0.6}, did)
STORE[k3] = made(0.7, lat=(32, 33)); did, _ = run("a")
check("and it is read once it is whole", isinstance(did, dict) and did["new"] == 1 and set(read(dest)[f"{D2:%Y-%m-%dT%H:%M:%SZ}"].values()) == {0.7}, did)
keep = dict(STORE)
for n, (what, body) in enumerate({"another satellite": made(platform="NOAA-20"), "other units": made(units="ug/L"), "impossible values": made(0.006), "not a netCDF file": b"<html>busy</html>" * 900}.items()):
    STORE.clear(); STORE.update({key(D1): body, key(D2): made(0.5)}); did, _ = run(f"bad{n}")
    check(f"{what}: that file is left out, the other day still comes", isinstance(did, dict) and did["days"] == 1 and len(did["bad"]) == 1 and set(read(dest)) == {f"{D2:%Y-%m-%dT%H:%M:%SZ}"}, did)
STORE.clear(); STORE.update({key(D1): made(0.006)}); did, _ = run("bad9")
check("nothing usable: an error and no file", isinstance(did, str) and not os.path.exists(dest), did)
STORE.clear(); STORE.update(keep); MODE["range"] = False; did, _ = run("norange"); MODE["range"] = True
check("a server that ignores ranges is refused", isinstance(did, str) and "range" in did, did)
STORE.clear(); STORE.update({key(D1 - dt.timedelta(hours=n)): b"<html>new layout</html>" * 900 for n in range(12)}); n_ = []
for _ in range(16): run("bad10"); n_.append(len(HITS))
check("files that never read: stopped after a few, then left alone", max(n_) <= 16 and n_[-1] == 1, n_)
STORE.clear(); STORE.update({key(D1 - dt.timedelta(hours=n)): made(0.2) for n in range(12)}); MODE["file"] = 503; n_ = []
for _ in range(4): run("busy"); n_.append(len(HITS))
MODE["file"] = 206; did, _ = run("busy")
check("a server that is busy: stopped after a few, and nothing is given up on", max(n_) <= 16 and isinstance(did, dict) and did["new"] == 12, (n_, did))
f_ = sorted((TMP / "busy").glob("*.npy")); f_[0].write_bytes(b""); f_[1].write_bytes(b"\x93NUMPY"); did, _ = run("busy")
check("a damaged kept pass is read again", isinstance(did, dict) and did["new"] == 2 and not did["bad"], did)
STORE.clear(); STORE.update(keep)
MODE["trickle"] = True; N.LIST_S, was = 2, N.LIST_S; t0 = time.time(); did, _ = run("a"); took = time.time() - t0; MODE["trickle"] = False; N.LIST_S = was
check("a listing that trickles in: stopped", isinstance(did, str) and took < 5, (did, took))
MODE["list"] = 503; did, _ = run("a"); MODE["list"] = 200
check("no listing: an error and no file", isinstance(did, str) and not os.path.exists(dest), did)
STORE.clear(); did, _ = run("a")
check("an empty listing: an error", isinstance(did, str), did)
STORE.update(keep); N.MIN_S, was = 1, N.MIN_S; MODE["sleep"] = 5; t0 = time.time(); did, _ = run("slow", 3); took = time.time() - t0; MODE["sleep"] = 0; N.MIN_S = was
check("a slow server: stopped at the budget", isinstance(did, str) and took < 9, (did, took))
# the hard end in the middle of the files, in a process of its own: it must also be able to exit, many times over
code = f"""
import sys, time, datetime as dt, numpy as np; sys.path.insert(0, {str(ROOT / "pipeline")!r})
import n21_aws as N
now = dt.datetime.now(dt.timezone.utc); N.MIN_S = 1
N.listing = lambda *a: {{f"{{now - dt.timedelta(minutes=n):%Y%m%d%H%M%S}}": (f"k{{n}}", 9) for n in range(20000)}}
N.read_file = lambda f: np.zeros((len(N.LATS), len(N.LONS)), np.float32)
try: print(N.update("o.csv", folder="n", budget=1.5)["left"])
except N.N21Error as e: print(e)
"""
hung, left = 0, ""
for n in range(8):
    w = TMP / f"exit{n}"; w.mkdir()
    try: r = subprocess.run([sys.executable, "-c", code], cwd=w, capture_output=True, text=True, timeout=25); left = r.stdout.strip()
    except subprocess.TimeoutExpired: hung += 1
check("stopped mid-way at the hard end, the build can still exit", hung == 0 and left.isdigit() and int(left) > 0, (hung, left))
# a time limit that rings while the pool starts a reader leaves one the pool never hears of, and the build waits for it for good
early = """import signal, multiprocessing.context as C
start_ = C.ForkProcess.start
def start(self):
    start_(self)
    if signal.getitimer(signal.ITIMER_REAL)[0]: signal.raise_signal(signal.SIGALRM)   # a time limit is set: let it ring here
C.ForkProcess.start = start
""" + code.replace("range(20000)", "range(30)").replace("budget=1.5", "budget=60")
w = TMP / "early"; w.mkdir()
try: r = subprocess.run([sys.executable, "-c", early], cwd=w, capture_output=True, text=True, timeout=25); say = (r.returncode, r.stdout.strip(), r.stderr[-300:])
except subprocess.TimeoutExpired: say = "still there after 25 s"
check("no time limit rings while the readers are being started: all read, and the build exits", say[:2] == (0, "0"), say)
# a file that crashes the reader itself
# time: all of it for a first read, a minute once recent passes are in hand
ends = []; w_ = N.cf.as_completed; N.cf.as_completed = lambda jobs, timeout=None: ends.append(timeout) or w_(jobs, timeout)
STORE.clear(); STORE.update(keep); run("top", 140); STORE[key(NOW - dt.timedelta(hours=20))] = made(0.2); run("top", 140); STORE[key(NOW - dt.timedelta(hours=16))] = made(0.2); run("top", 140); N.cf.as_completed = w_
check("the first read has the whole budget, a top-up a minute", ends[0] and ends[0] > 100 and ends[-1] <= N.TOPUP_S, ends)
STORE.clear(); STORE.update(keep); bad_ = key(D1 + dt.timedelta(minutes=5)); STORE[bad_] = b"x" * 100; r_ = N.read_file
N.read_file = lambda f: os.kill(os.getpid(), 11) if f.raw.size == 100 else r_(f); d_ = []
for n in range(5):   # one more good file each build
    d_.append(run("crash")[0]); STORE[key(D1 + dt.timedelta(minutes=n, seconds=30))] = made(0.2)
check("a file that crashes the reader: said, the good ones beside it still read in that build, given up on after three", all(isinstance(d, dict) for d in d_) and [d["new"] for d in d_] == [5, 1, 1, 1, 1] and [len(d["bad"]) for d in d_] == [1, 1, 1, 0, 0] and "crashed" in str(d_[0]["bad"]), d_)
STORE.clear(); STORE.update(keep)
N.read_file = lambda f: os.kill(os.getpid(), 11); d_ = [run("allcrash")[0] for _ in range(4)]; N.read_file = r_; d5, _ = run("allcrash")
check("a reader that crashes on everything: no file is blamed for it", all(isinstance(d, str) for d in d_) and isinstance(d5, dict) and d5["new"] == 5, (d_, d5))
did, _ = run("a", 5)
check("no time left in the build: not started", isinstance(did, str) and not HITS, did)

# ---------- 3. fetch.py's choice ----------
os.chdir(TMP); os.makedirs("in", exist_ok=True); BOX = [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1]
stamp = lambda t: f"{t:%Y-%m-%dT%H:%M:%SZ}"
def csv(path, t): open(path, "w").write(N.HEADER + f"{stamp(t)},0.0,33.0,-118.0,0.2\n")
def choose(amazon, erddap, hand=None, hand_h=5):
    """amazon, erddap, hand: the newest pass each has, or None -> (newest pass in use or None, was ERDDAP asked, report)"""
    for f in os.listdir("in"):
        if os.path.isfile("in/" + f): os.remove("in/" + f)
    asked, report, status = [], {}, {"v_N21": {"good": fetch.iso(NOW - dt.timedelta(hours=hand_h)), "box": BOX}} if hand else {}
    if hand: csv("in/v_N21.last", hand)
    def upd(part, **k):
        if not amazon: raise N.N21Error("down")
        csv(part, amazon); return {"new": 1, "left": 0, "bad": []}
    def get(name, urls, rep, known_gone=False):
        asked.append(1)
        if erddap: csv("in/v_N21.csv", erddap); rep[name] = {"ok": True, "url": "erddap", **fetch.check(name, "in/v_N21.csv")[1]}
        else: rep[name] = {"ok": False, "errors": [{"curl": "404"}]}
        return bool(erddap)
    global STATUS; STATUS = status
    was = N.update, fetch.get; N.update, fetch.get = upd, get
    try: fetch.color_from_amazon("v_N21", [], status, report)
    finally: N.update, fetch.get = was
    fetch.settle("v_N21", report, status); left = [f for f in os.listdir("in") if ".part" in f]
    return (fetch.check("v_N21", "in/v_N21.csv")[1]["last"] if os.path.exists("in/v_N21.csv") else None), bool(asked), report["v_N21"], left
OLD = noon(13)
u, asked, r, left = choose(D1, OLD); check("Amazon works: used, ERDDAP not asked", u == stamp(D1) and not asked and r["ok"] and not left, (u, asked, r, left))
u, asked, r, left = choose(None, OLD, D1); check("Amazon fails: the newer copy in hand stands, not ERDDAP's older map", u == stamp(D1) and r.get("stale") and not left, (u, r, left))
u, asked, r, _ = choose(None, OLD); check("Amazon fails with nothing in hand: ERDDAP's", u == stamp(OLD) and asked, (u, r))
u, asked, r, _ = choose(None, OLD, D1, 80); check("a copy over 72 hours in hand doesn't stand", u == stamp(OLD), (u, r))
u, asked, r, _ = choose(None, D1, D2); check("Amazon fails and ERDDAP is newer: ERDDAP's", u == stamp(D1) and not r.get("stale"), (u, r))
u, asked, r, _ = choose(noon(6), D1); check("Amazon answers but is days old: the newer ERDDAP map", u == stamp(D1) and asked, (u, r))
u, asked, r, left = choose(noon(6), OLD); check("Amazon is days old and ERDDAP older: Amazon's", u == stamp(noon(6)) and not left, (u, r, left))
u, asked, r, left = choose(D2, None, D1); check("Amazon answers with an older map than the copy in hand: the copy stands", u == stamp(D1) and r.get("stale") and not left, (u, r, left))
u, asked, r, left = choose(noon(6), None, D1); check("the same when Amazon stalled and ERDDAP is down", u == stamp(D1) and r.get("stale") and not left, (u, r, left))
u, asked, r, _ = choose(D1, None, D1); check("the same newest pass: the fresh download", u == stamp(D1) and not r.get("stale") and STATUS["v_N21"]["src"] == "Amazon", (u, r))
csv("in/v_N21.last", D1); fetch.n21_switched_off(STATUS); check("switched off: Amazon's copy goes", not os.path.exists("in/v_N21.last") and "src" not in STATUS["v_N21"], STATUS)
choose(None, D1); csv("in/v_N21.last", D1); fetch.n21_switched_off(STATUS); check("switched off: ERDDAP's copy stays", os.path.exists("in/v_N21.last"), STATUS)
u, asked, r, left = choose(D1 - dt.timedelta(minutes=90), None, D1); check("the same day again with an earlier time (another file came): the fresh one", u == stamp(D1 - dt.timedelta(minutes=90)) and not r.get("stale"), (u, r))
late, was = [], (N.update, fetch.get, fetch.elapsed_s); N.update = lambda p, budget=0, **k: late.append(budget) or (_ for _ in ()).throw(N.N21Error("x")); fetch.get = lambda *a, **k: False
for e in (100, 300, 500): fetch.elapsed_s = lambda e=e: e; fetch.color_from_amazon("v_N21", [], {}, {})
N.update, fetch.get, fetch.elapsed_s = was
check("late in a slow build Amazon isn't started, so ERDDAP's try and the settling still fit", late[0] == N.BUDGET_S and all(b < N.MIN_S or e + b + fetch.BUDGET <= fetch.LIMIT_S - 200 for e, b in zip((100, 300, 500), late)), late)
u, asked, r, _ = choose(None, None); check("neither, nothing in hand: missing", u is None and not r["ok"], (u, r))
for f in os.listdir("in"):
    if os.path.isfile("in/" + f): os.remove("in/" + f)
src = (PIPE / "fetch.py").read_text(); yml = (ROOT / ".github/workflows/daily.yml").read_text()
check("on by default in the build, off with the variable at 0", "SFC_N21_AWS: ${{ vars.SFC_N21_AWS || '1' }}" in yml and src.index("if n21: color_from_amazon(") < src.index("for g in GRID:\n            if g is n21"))

# whole builds in a row, with what each leaves behind (the other feeds fail; no network)
def builds(folder):
    w = TMP / folder; w.mkdir(exist_ok=True); os.chdir(w); out = []
    was = fetch.get, fetch.settle, sys.argv; sys.argv = ["fetch.py"]; os.environ["SFC_N21_AWS"] = "1"
    fetch.get = lambda name, urls, rep, known_gone=False: rep.update({name: {"ok": False, "errors": [{"curl": "down"}]}}) or False
    import goes, ndbc; g_, n_ = goes.fetch_days, ndbc.table; goes.fetch_days = lambda **k: {}; ndbc.table = lambda *a, **k: ""
    try: fetch.main()
    except SystemExit: pass
    finally: fetch.get, _, sys.argv = was; goes.fetch_days, ndbc.table = g_, n_; os.environ.pop("SFC_N21_AWS"); os.chdir(TMP)
    rep = json.load(open(w / "fetch_report.json")); return rep["v_N21"], (sum(fetch.clear_spots(w / "in/v_N21.csv").values()) if (w / "in/v_N21.csv").exists() else 0), rep
STORE.clear(); a_, b_ = key(D1), key(D1 + dt.timedelta(seconds=86)); STORE[b_] = made(0.3, lat=(0, 31.5))
r1, n1, p1 = builds("row"); STORE[a_] = made(0.2, lat=(31.5, 90)); r2, n2, p2 = builds("row"); r3, n3, p3 = builds("row")
check("a pass whose first file comes late: the next build shows all of it", r1["ok"] and n2 > 2 * n1 and n3 == n2 and not r2.get("stale") and not r3.get("stale"), (n1, n2, n3, r2))
check("and it stands alone", p2.get("chl_alone", {}).get("by") == "NOAA-21" and (TMP / "row/in/CHL_OK").read_text() == "NOAA-21", p2)
MODE["list"] = 503; r4, n4, _ = builds("row"); MODE["list"] = 200
check("Amazon down in the next build: the copy stands", r4.get("stale") and n4 == n2, (r4, n4))

# ---------- 4. when NOAA-21 stands alone ----------
S3 = ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B")
def local(have, switch="1"):
    """fetch.py --local on small files: have = {feed: newest time}. -> (in/CHL_OK's word or None, the report)"""
    w = pathlib.Path(tempfile.mkdtemp(dir=TMP)); (w / "src").mkdir()
    for f, t in have.items():
        if isinstance(t, dict): N.write_csv(w / "src" / f"{f}.csv", [(k, np.where(np.arange(len(N.LATS) * len(N.LONS)).reshape(len(N.LATS), -1) < n, 0.2, np.nan)) for k, n in t.items()])
        else: csv(w / "src" / f"{f}.csv", t)
    p = subprocess.run([sys.executable, str(PIPE / "fetch.py"), "--local", "src"], cwd=w, capture_output=True, text=True, env={**os.environ, "SFC_N21_AWS": switch})
    return ((w / "in/CHL_OK").read_text() if (w / "in/CHL_OK").exists() else None), json.load(open(w / "fetch_report.json"))
CLEAR = {D2: 20000, D1: 20000}
w, r_ = local({"v_N21": {noon(12): 20000, D1: 300}}); check("clear long ago and cloudy now: no color map", w is None and "chl_alone" not in r_, w)
w, r_ = local({"v_N21": {D2: 20000, D1: 300}}); check("the clear pass counts, not the cloudy newer one", w == "NOAA-21" and r_["chl_alone"]["last"] == stamp(D2), r_.get("chl_alone"))
w, rep = local({"v_N21": CLEAR}); check("no Sentinel-3, a recent NOAA-21: alone", w == "NOAA-21" and rep["chl_alone"] == {"by": "NOAA-21", "last": stamp(D1)} and rep["chl_ok"] is False, (w, rep))
w, r_ = local({"v_N21": CLEAR, "m_S3A": D1, "m_S3B": D1, "olci_S3A": D1}); check("one Sentinel-3 file missing: alone", w == "NOAA-21", w)
w, r_ = local({"v_N21": D1, **{f: D1 for f in S3}}); check("Sentinel-3 there: as before", w == "ok" and "chl_alone" not in r_, w)
w, r_ = local({"v_N21": {noon(7): 20000}}); check("NOAA-21 a week old: no color map", w is None and "chl_alone" not in r_, w)
w, r_ = local({}); check("neither: no color map", w is None, w)
w, r_ = local({"v_N21": CLEAR}, "0"); check("switched off: no color map, as before", w is None and "chl_alone" not in r_, w)
L, _ = heads.lines(rep, {}, False); L = [l for l in L if "water color" in l]
check("the heads-up says NOAA-21 alone and estimated", len(L) == 1 and "NOAA-21 satellite alone" in L[0] and "estimated calibration" in L[0], L)
L, _ = heads.lines(rep, {}, True); check("a failed build doesn't say it", not any("NOAA-21" in l for l in L), L)

def heads_main(chl):
    w = pathlib.Path(tempfile.mkdtemp(dir=TMP)); (w / "p/in").mkdir(parents=True); (w / "web/data").mkdir(parents=True)
    json.dump({"chl": chl}, open(w / "web/data/app.json", "w")); json.dump({**rep, "run_utc": fetch.iso(dt.datetime.now(dt.timezone.utc))}, open(w / "p/fetch_report.json", "w"))
    p = subprocess.run([sys.executable, str(PIPE / "heads.py")], cwd=w / "p", capture_output=True, text=True); return [l for l in json.load(open(w / "web/data/app.json")).get("heads", [p.stderr]) if "ater color" in l]
a_, b_ = heads_main({"days": ["Dec 20", "Dec 21"]}), heads_main(None)
check("the heads-up speaks of a map only when there is one", len(a_) == 1 and "NOAA-21 satellite alone" in a_[0] and "newest look Dec 21" in a_[0] and len(b_) == 1 and "missing today" in b_[0], (a_, b_))

# ---------- 5. big_chl.py on NOAA-21 alone ----------
w = TMP / "chl"; (w / "in").mkdir(parents=True)
for f in ("big_chl.py", "big_cfg.py", "s3join.py", "b_sea.npy", "b_ds.npy"): shutil.copy(PIPE / f, w / f)
sea, ds = np.load(PIPE / "b_sea.npy").astype(bool), np.load(PIPE / "b_ds.npy")
from big_cfg import RES, LAT0, LON0
la_, lo_ = np.array(N.LATS), np.array(N.LONS); G, H = np.meshgrid(la_, lo_, indexing="ij")
T = lambda k: 10 ** (-0.8 + 0.12 * np.sin(H * 9 + 0.6 * k) * np.cos(G * 7))
N.write_csv(w / "in/v_N21.csv", [(noon(6 - k), T(k)) for k in range(5)]); (w / "in/CHL_OK").write_text("NOAA-21")
(w / "in/m_S3A.csv").write_text("half a file"); shutil.copy(w / "in/v_N21.csv", w / "in/v_N20.csv")   # neither may be read
np.save(w / "b_bestF.npy", np.where(sea, 62.0, np.nan))
p = subprocess.run([sys.executable, "big_chl.py"], cwd=w, capture_output=True, text=True, timeout=280, env={**os.environ, "SFC_PACE": "1"})
R = pickle.load(open(w / "b_chl.pkl", "rb")) if p.returncode == 0 else None
check("big_chl.py runs without Sentinel-3", R is not None, p.stderr[-600:])
if R:
    check("every day is marked estimated, from NOAA-21", R["cest"] == ["NOAA-21"] * 5 and R["cpmBy"] == "NOAA-21" and R["cs3"] is False, (R["cest"], R["cpmBy"]))
    got = R["ccube"][-1][sea & (ds > 3)]; k = np.array([np.nanmedian(np.log10(T(4)))]) - 0.174
    check("its level is the usual match to Sentinel-3", abs(np.nanmedian(got) - k[0]) < 0.02, (np.nanmedian(got), k))
    words = " ".join([R["cstats"]["stamp"], R["cstats"]["what"], R["cstats"]["result"], R["clede"], *R["cnotes"]])
    check("its words never credit Sentinel-3 with a look", "OLCI" not in words and "Sentinel-3 pass" not in words and "estimated calibration" in R["cstats"]["stamp"] and "no clear morning" not in words, words)
N.write_csv(w / "in/v_N21.csv", [(noon(12), T(0)), (noon(2), np.where((np.indices(G.shape).sum(0) % 3) == 0, T(1), np.nan))])   # clear long ago, broken cloud since
p = subprocess.run([sys.executable, "big_chl.py"], cwd=w, capture_output=True, text=True, timeout=280)
check("only an old day clear enough: no map, and it says why", p.returncode != 0 and "no day under 5 days old" in p.stderr, (p.returncode, p.stderr[-300:]))
check("make_app_data.py hands it to the app", '{"s3": False} if D.get("cs3") is False' in (PIPE / "make_app_data.py").read_text())

# ---------- 6. the app's words ----------
if BASE:
    import asyncio
    from playwright.async_api import async_playwright
    import patient   # waits count the page's own time
    sys.path.insert(0, str(ROOT / "tools")); from fresh import fresh_data
    async def look(alone):
        async with async_playwright() as p:
            b = await p.chromium.launch(); ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles"); await fresh_data(ctx)
            async def app_json(route):
                r = await route.fetch(); d = await r.json(); d["chl"].update(days=["Dec 1", "Dec 2", "Dec 6"], pm=True, pmBy="NOAA-21")
                if alone: d["chl"].update(s3=False, est=["NOAA-21"] * 3)
                await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
            await ctx.route("**/data/app.json*", app_json)
            st = json.dumps(json.dumps({"mode": "temps", "ov": "chl", "cross": False, "cur": "off", "legMini": True, "port": 0}))
            await ctx.add_init_script(f"localStorage.setItem('sfc.state', {st}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now()));")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_timeout(3500)
            out = await pg.evaluate("() => [document.querySelector('#tbNote').textContent, document.querySelector('.leaflet-control-attribution').textContent]")
            await pg.set_viewport_size({"width": 1280, "height": 800}); await pg.wait_for_timeout(500)   # (room for every name on the one-line credits)
            errs.append(await pg.evaluate("() => document.querySelector('#crSrc').textContent")); await b.close(); return *out, errs
    async def both(): return await look(True), await look(False)
    (n1, c1, e1), (n0, c0, e0) = asyncio.run(both()); l1, l0 = e1.pop(), e0.pop()
    check("the one-line credits don't name Copernicus either, and do with Sentinel-3", "Copernicus" not in l1 and "NOAA" in l1 and "Copernicus" in l0, (l1, l0))
    check("the Temps bar says NOAA-21 alone, estimated", n1.strip().startswith("Dec 1–Dec 6") and ". NOAA-21 satellite alone, estimated calibration (Sentinel-3 isn’t arriving)." in n1 and n1.count("estimated") == 1 and not e1, (n1, e1))
    check("the map credit names NOAA-21, not Sentinel-3", "NOAA-21" in c1 and "Sentinel-3" not in c1, c1)
    check("with Sentinel-3 both stay as they were", "look: Sentinel-3 (morning) + NOAA-21 (afternoon) satellites." in n0 and "alone" not in n0 and "Copernicus Sentinel-3" in c0 and not e0, (n0, c0, e0))
srv.shutdown(); os.chdir(ROOT); shutil.rmtree(TMP, ignore_errors=True)
print(f"FAILED: {fails}" if fails else "all passed"); sys.exit(1 if fails else 0)
