#!/usr/bin/env python3
"""The wind forecast always ships (Dec 13, 2026). In build 49145446097 the workflow's `timeout 420` killed pipeline/wind.py:
the NWS had answered all 35 requests, but the wave model's server (PacIOOS) didn't answer, and the wave step had no deadline
of its own (two 75 s tries, a 75 s curl try, then the CSV form: 90 s and a 90 s curl try). Nothing was written, the log was
empty (buffered prints) and the site went out without data/wind.json.

  A. one hard deadline for the whole script: it finishes on its own, before the workflow's limit, with this run's wind or the
     last good copy, and exits 0 with a clear line
  B. its output is flushed line by line, so a killed run still shows where the time went
  C. the safety net outside the script (pipeline/check.py): a missing or failing wind.json gets the last good copy back
     (the cache copy in/wind_last.json or the live site's), held to the live copy's limits, like currents.json's kept grids
  D. the app's heads-up lines say when the wind forecast is an old copy or missing (pipeline/heads.py)
  E. no extra requests to the NWS: the same 35 as before
Runs wind.py for real, against a fake NWS and a fake wave server on this machine.     python3 tools/test_wind_safety.py
"""
import datetime as dt, http.server, json, os, re, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
import wind as W   # noqa: E402

fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}  {str(info)[-1200:]}")

UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
ISO = lambda t: t.isoformat(timespec="seconds")


# ---------- the fake servers ----------
def dwml(pts):
    """An NDFD answer for these points: wind, gusts, direction and seas every 3 hours for 5 days (what parse() reads)."""
    t0 = NOW.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=NOW.hour % 3 + 3)
    times = [t0 + dt.timedelta(hours=3 * k) for k in range(45)]
    lay = "<time-layout><layout-key>k-p3h-n45-1</layout-key>" + "".join(f"<start-valid-time>{ISO(t)}</start-valid-time>" for t in times) + "</time-layout>"
    vals = lambda v: "".join(f"<value>{v}</value>" for _ in times)
    loc, par = [], []
    for n, (a, b) in enumerate(pts, 1):
        loc.append(f'<location><location-key>point{n}</location-key><point latitude="{a:.2f}" longitude="{b:.2f}"/></location>')
        par.append(f'<parameters applicable-location="point{n}"><wind-speed type="sustained" time-layout="k-p3h-n45-1">{vals(12)}</wind-speed>'
                   f'<wind-speed type="gust" time-layout="k-p3h-n45-1">{vals(18)}</wind-speed><direction type="wind" time-layout="k-p3h-n45-1">{vals(290)}</direction>'
                   f'<water-state time-layout="k-p3h-n45-1"><waves type="significant">{vals(4)}</waves></water-state></parameters>')
    return f'<?xml version="1.0"?><dwml version="1.0"><data>{"".join(loc)}{lay}{"".join(par)}</data></dwml>'.encode()

class Fake(http.server.BaseHTTPRequestHandler):
    nws = "answer"; waves = "hang"; count = 0; lock = threading.Lock()
    def log_message(self, *a): pass
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path.startswith("/ndfd"):
            with Fake.lock: Fake.count += 1
            if Fake.nws == "hang": time.sleep(120); return
            q = urllib.parse.parse_qs(u.query)["listLatLon"][0]
            pts = [tuple(float(x) for x in p.split(",")) for p in q.split()]
            body = dwml(pts)
        else:   # the wave model
            if Fake.waves == "hang": time.sleep(120); return
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}"

ENV = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy", "github_repository")}
RUN = ("import sys; sys.path.insert(0, {pipe!r}); sys.argv = ['wind.py']; import wind; "
       "wind.API = {base!r} + '/ndfd'; wind.WW3 = {base!r} + '/erddap/griddap/ww3_global.csv'; wind.main()")

def good_copy(built_h_ago=3, reach_h=60, **extra):
    """a saved wind.json, built so many hours ago, reaching so many hours past now"""
    n = W.NX * W.NY; b = NOW - dt.timedelta(hours=built_h_ago)
    ts = [b.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=3 * k) for k in range(int((reach_h + built_h_ago) / 3) + 1)]
    row = lambda c: [c * n for _ in ts]
    return {"built": ISO(b), "src": "National Weather Service gridded forecast (NDFD)", "lat0": W.LAT0, "lon0": W.LON0, "res": W.RES,
            "nx": W.NX, "ny": W.NY, "t": [ISO(t) for t in ts], "s": row("/"), "g": row("5"), "d": row("I"), "w": row("+"), "r": row("!"), "x": row("!"), **extra}

def farm(copy=None):
    """a throwaway pipeline folder (wind.py writes ../web/data/wind.json and in/wind_last.json from it)"""
    d = tempfile.mkdtemp(prefix="windsafe-"); os.makedirs(f"{d}/pipeline/in"); os.makedirs(f"{d}/web/data")
    if copy is not None: json.dump(copy, open(f"{d}/pipeline/in/wind_last.json", "w"))
    return d

def run_wind(d, env, limit, sigterm_after=None):
    """wind.py as the workflow runs it (output to a pipe, so buffered unless the script flushes), stopped at `limit` seconds"""
    p = subprocess.Popen([sys.executable, "-c", RUN.format(pipe=str(PIPE), base=BASE)], cwd=f"{d}/pipeline", env={**ENV, "SFC_REQ_LOG": f"{d}/req.log", **env},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    t = time.time()
    if sigterm_after:
        time.sleep(sigterm_after); p.send_signal(signal.SIGTERM)   # what `timeout 420` does at 420 s
    try: out, _ = p.communicate(timeout=limit); rc = p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL); out, _ = p.communicate(); rc = "killed"
    return rc, out.decode(errors="replace"), time.time() - t

def wind_out(d):
    try: return json.load(open(f"{d}/web/data/wind.json"))
    except (OSError, ValueError): return None


# ---------- A. one hard deadline for the whole script ----------
# A1. the Dec 13 case: the NWS answers every request; the wave model's server never answers. With a 30-second deadline wind.py
# must finish with this run's wind, before the deadline, on its own.
Fake.nws, Fake.waves, Fake.count = "answer", "hang", 0
d1 = farm()
rc, out, took = run_wind(d1, {"WIND_DEADLINE": "30"}, limit=45)
w = wind_out(d1)
check("A1. the wave server never answers (Dec 13): wind.py finishes on its own before its deadline, exit 0", rc == 0 and took < 30, (rc, round(took), out[-800:]))
check("A1b. ... with this run's wind (built now, not a kept copy), the waves left out", w is not None and not w.get("kept") and abs((dt.datetime.fromisoformat(w["built"]) - NOW).total_seconds()) < 120 and "p" not in w,
      w and {k: w[k] for k in ("built",) if k in w})
check("A1c. ... and the log says the wave model ran out of time", re.search(r"waves:.*(no time left|out of time|deadline)", out or ""), out[-800:])
NWS_A1 = Fake.count

# A2. something waits past the deadline (here the NWS, with its own budget set past the deadline): at the deadline wind.py writes
# the last good copy (the cache copy), marks it kept, says so in one clear line and exits 0.
Fake.nws, Fake.count = "hang", 0
d2 = farm(good_copy(built_h_ago=3))
rc, out, took = run_wind(d2, {"WIND_DEADLINE": "6", "WIND_BUDGET": "100", "WIND_BUDGET_ALL": "200"}, limit=25)
w = wind_out(d2)
check("A2. a wait past the deadline: wind.py stops at its deadline by itself, exit 0", rc == 0 and 5 < took < 15, (rc, round(took), out[-800:]))
check("A2b. ... wind.json is the last good copy, marked kept", w is not None and w.get("kept") == "cache copy" and w["built"] == good_copy(3)["built"], w and w.get("kept"))
check("A2c. ... with one clear line naming the deadline and the copy", re.search(r"deadline.*kept the last good copy \(cache copy, built", out or ""), out[-800:])
NWS_A2 = Fake.count

# A3. the same with no good copy anywhere: a warning, exit 1 (the safety net in check.py and the heads-up line take over), quickly
d3 = farm(good_copy(built_h_ago=90, reach_h=-40))
rc, out, took = run_wind(d3, {"WIND_DEADLINE": "6", "WIND_BUDGET": "100", "WIND_BUDGET_ALL": "200"}, limit=25)
check("A3. past the deadline with no good copy: exit 1 and a ::warning:: line, no half-written file", rc == 1 and took < 15 and "::warning::" in out and wind_out(d3) is None
      and not os.path.exists(f"{d3}/web/data/wind.json"), (rc, round(took), out[-600:]))

# A4. the default numbers fit the workflow: the deadline, plus the time the fallback may take, plus the last-resort stop, stay
# under daily.yml's limit for the step, and every phase's own budget ends before the deadline
yml = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
m = re.search(r"timeout (\d+) python3 (?:-u )?wind\.py", yml)
lim = int(m.group(1)) if m else 0
dl, gr, kill = getattr(W, "DEADLINE", None), getattr(W, "GRACE", None), getattr(W, "KILL_AFTER", None)
check("A4. defaults: deadline + fallback time + last-resort stop < the workflow's limit, with 10 s to spare",
      None not in (dl, gr, kill) and dl + gr <= kill and kill + 10 <= lim, (dl, gr, kill, lim))
check("A4b. ... and the NWS budgets (WIND_BUDGET, WIND_BUDGET_ALL) end before the deadline", dl is not None and W.BUDGET < W.BUDGET_ALL < dl, (W.BUDGET, W.BUDGET_ALL, dl))


# ---------- B. flushed output ----------
Fake.nws = "hang"
d4 = farm()
rc, out, took = run_wind(d4, {"WIND_DEADLINE": "60", "WIND_BUDGET": "50"}, limit=20, sigterm_after=3)
check("B1. killed from outside after 3 s (as `timeout` does), the log already shows what wind.py was doing", re.search(r"wind: asking the NWS", out or ""), (rc, out[-400:]))
check("B2. daily.yml runs it unbuffered too (python3 -u)", re.search(r"timeout \d+ python3 -u wind\.py", yml), m and m.group(0))


# ---------- C. the safety net outside the script: pipeline/check.py ----------
import check as C   # noqa: E402
import io, contextlib   # noqa: E402

def run_check(d, live=None):
    """check.py's main() in folder d (pipeline/ with ../web/data), the live site's copy faked; its printed lines"""
    keep = (os.getcwd(), C.live_copy, sys.argv[:])
    os.chdir(f"{d}/pipeline"); C.live_copy = lambda name: (json.dumps(live).encode() if live is not None and name == "wind.json" else None); sys.argv = ["check.py"]
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            try: C.main()
            except SystemExit: pass
    finally: os.chdir(keep[0]); C.live_copy = keep[1]; sys.argv = keep[2]
    return buf.getvalue()

d5 = farm(good_copy(built_h_ago=2))
out = run_check(d5); w = wind_out(d5)
check("C1. wind.json missing after the step: check.py puts back the cache copy (in/wind_last.json), marked kept, and says so",
      w is not None and w.get("kept") == "cache copy" and re.search(r"wind\.json.*(restored|put back).*cache copy", out), out[-600:])
d6 = farm(good_copy(built_h_ago=50, reach_h=-10))   # the cache copy has run out
out = run_check(d6, live=good_copy(built_h_ago=4)); w = wind_out(d6)
check("C2. ... the live site's copy when the cache copy is too old", w is not None and w.get("kept") == "live site" and "live site" in out, out[-600:])
d7 = farm(good_copy(built_h_ago=2))
json.dump(good_copy(built_h_ago=40, reach_h=20), open(f"{d7}/web/data/wind.json", "w"))   # an old copy left in place
out = run_check(d7); w = wind_out(d7)
check("C3. wind.json too old after the step: replaced by the newer cache copy, marked kept", w is not None and w.get("kept") == "cache copy" and w["built"] == good_copy(2)["built"], out[-600:])
check("C4. a kept copy is held to the live copy's limits (a day ahead), like currents.json's kept grids; a fresh one to 36 hours",
      C.check_wind(good_copy(built_h_ago=1, reach_h=30, kept="cache copy")) == [] and C.check_wind(good_copy(built_h_ago=1, reach_h=30)) != [],
      (C.check_wind(good_copy(built_h_ago=1, reach_h=30, kept="cache copy")), C.check_wind(good_copy(built_h_ago=1, reach_h=30))))
d8 = farm()
out = run_check(d8); w = wind_out(d8)
check("C5. no good copy anywhere: wind.json stays out, and the line says the app goes without it", w is None and re.search(r"wind\.json.*no good copy", out), out[-600:])


# ---------- D. the app's heads-up lines: pipeline/heads.py ----------
import heads as Hd   # noqa: E402
Hd.NOW = NOW
wl = getattr(Hd, "wind_lines", lambda d: None)
check("D1. a wind forecast built this run: no line", wl(good_copy(built_h_ago=0.5)) == [], wl(good_copy(built_h_ago=0.5)))
x = wl(good_copy(built_h_ago=5, kept="cache copy"))
check("D2. a kept copy: one line saying the wind forecast is the last good copy, and from when", isinstance(x, list) and len(x) == 1 and "wind forecast" in x[0].lower()
      and "last good copy" in x[0] and Hd.say(NOW - dt.timedelta(hours=5)) in x[0], x)
x = wl(good_copy(built_h_ago=9))
check("D3. an unmarked copy 9 hours old is called out the same way", isinstance(x, list) and len(x) == 1 and "last good copy" in x[0], x)
x = wl(None)
check("D4. no wind.json: one line saying the wind forecast is missing", isinstance(x, list) and len(x) == 1 and "wind forecast" in x[0].lower() and "missing" in x[0], x)
d9 = farm(); os.makedirs(f"{d9}/web/data", exist_ok=True)
json.dump({"heads": [], "asof": "x"}, open(f"{d9}/web/data/app.json", "w"))
json.dump(good_copy(built_h_ago=5, kept="live site"), open(f"{d9}/web/data/wind.json", "w"))
keep = (os.getcwd(), sys.argv[:]); os.chdir(f"{d9}/pipeline"); sys.argv = ["heads.py"]
try:
    with contextlib.redirect_stdout(io.StringIO()): Hd.main()
finally: os.chdir(keep[0]); sys.argv = keep[1]
app = json.load(open(f"{d9}/web/data/app.json"))
check("D5. heads.py puts the wind line into app.json's heads (what the app shows) and status.json", any("wind forecast" in h.lower() for h in app.get("heads", []))
      and "wind" in json.load(open(f"{d9}/web/data/status.json")), app.get("heads"))


# ---------- E. no extra requests to the NWS ----------
want = -(-W.NY * W.NX // W.CHUNK) + -(-W.FAR[3] * W.FAR[4] // W.CHUNK)
check(f"E1. a full run asks the NWS exactly {want} times, as before (main grid and Baja, 100 points a request)", NWS_A1 == want, (NWS_A1, want))
check("E2. a run stopped at its deadline asks no more than that", NWS_A2 <= want, (NWS_A2, want))
src = (PIPE / "check.py").read_text() + (PIPE / "heads.py").read_text()
check("E3. the safety net and the heads-up lines ask no NOAA or NWS server (only the live site, as before)", not re.search(r"noaa\.gov|weather\.gov", src))

srv.shutdown()
for d in (d1, d2, d3, d4, d5, d6, d7, d8, d9): shutil.rmtree(d, ignore_errors=True)
print(f"{passes} passed, {len(fails)} failed")
print("ALL PASS" if not fails else f"FAIL {fails}")
sys.exit(1 if fails else 0)
