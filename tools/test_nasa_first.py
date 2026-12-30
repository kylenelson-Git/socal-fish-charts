"""The sharp map and the gap-free blend from NASA first, NOAA only when that fails or is late (SFC_NASA_FIRST=1; pipeline/fetch.py nasa_first;
the spec's "NASA first for the sharp temperature map and the gap-free blend: the requirement", Dec 24, 2026). No network: the made-up
files and fake NASAs of test_mur_nasa.py and test_l3s_nasa.py (their own parts above the first case), and a fake NOAA.
    python3 tools/test_nasa_first.py"""
import contextlib, io, json, os, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
def head_of(name, stop):   # the other test's fakes, without its cases
    src = (HERE / name).read_text(); ns = {"__file__": str(HERE / name), "__name__": "fakes"}; exec(compile(src[:src.index(stop)], name, "exec"), ns); return ns
S = head_of("test_l3s_nasa.py", "\nSTAMP = fetch.EXPECT"); sharp_src = os.path.abspath("src")
B = head_of("test_mur_nasa.py", "\nn = Nasa(); code, rep, st, out = run(n, noaa=1)")
import shutil, datetime as dt, re, time
fetch, heads, polite, pace, l3s, M = (B[k] for k in ("fetch", "heads", "polite", "pace", "l3s_nasa", "M")); heads.NOW = fetch.NOW
fails, check, day, sday, BOX = B["fails"], B["check"], B["day"], S["day"], [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1]
Blend = B["Nasa"]
class Both:
    """One NASA with both maps; `blend` and `sharp` are the two fakes, `bad` an HTTP error per host for both."""
    def __init__(s, blend=range(1, 8), sharp=range(1, 8), bad=None, **kw): s.b, s.s, s.log = Blend(days=blend, bad=bad, **kw), S["Nasa"](days=sharp, bad=bad), []
    def __call__(s, req, timeout):
        u = req.full_url; s.log.append(u); f = s.s if "L3S" in u or (s.last is s.s and "urs." in u) else s.b; s.last = f; return f(req, timeout)
    last = None; n = lambda s, part: sum(part in u for u in s.log)
REFUSAL = ["curl: (22) error: 403"]; real_get = fetch.get; fetch.DEAD_FILE = os.path.abspath("dead-hosts.txt")
def run(nasa, blend=None, sharp=None, copy=None, scopy=None, age_h=5, via=None, keep=False, first="1", mur="1", l3="1", login=True):
    """fetch.main(). blend, sharp: NOAA's newest day (days ago), or None when it fails; copy, scopy: the copies in hand (via: whose)."""
    if not keep:
        shutil.rmtree("in", ignore_errors=True); os.mkdir("in"); s = {}; good = fetch.iso(fetch.NOW - dt.timedelta(hours=age_h))
        for name, c, d in (("m_mur", copy, "src"), ("m_l3s", scopy, sharp_src)):
            if c: shutil.copy(f"{d}/noaa{c}.csv", f"in/{name}.csv"); s[name] = {"good": good, "box": BOX, **({"via": via, "via_good": good} if via else {})}
        json.dump(s, open("in/status.json", "w"))
    asked = []
    def get(name, urls, report, **kw):
        asked.append(name); k = {"m_mur": blend, "m_l3s": sharp}.get(name, 0)
        if k is None: report[name] = {"ok": False, "errors": [{"url": "u", "curl": REFUSAL[0], "unknown": False}], "unknown": False}; return False
        shutil.copy({"m_mur": f"src/noaa{k}.csv", "m_l3s": f"{sharp_src}/noaa{k}.csv"}.get(name, f"src/{name}.csv"), f"in/{name}.csv"); ok, info = fetch.check(name, f"in/{name}.csv"); report[name] = {"ok": ok, "url": "NOAA", **info}; return ok
    fetch.get = get; fetch.nasa_spent[0] = 0; pace.default_http = lambda: nasa; open(polite.LOG, "w").close(); fetch.T_START = time.monotonic()
    os.environ.update(SFC_NASA_FIRST=first, SFC_MUR_NASA=mur, SFC_L3S_NASA=l3, EARTHDATA_USERNAME=B["USER"], EARTHDATA_PASSWORD=B["PW"])
    if not login: [os.environ.pop(k) for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD")]
    sys.argv = ["fetch.py"]; out = io.StringIO(); code = 0
    try:
        with contextlib.redirect_stdout(out): fetch.main()
    except SystemExit as e: code = e.code or 0
    rep, st = json.load(open("fetch_report.json")), json.load(open("in/status.json")); r = type("R", (), {})()
    r.code, r.rep, r.st, r.out, r.b, r.s, r.asked = code, rep, st, out.getvalue(), rep["m_mur"], rep["m_l3s"], [a for a in asked if a in ("m_mur", "m_l3s")]
    r.head = [x for x in heads.lines(rep, st, False)[0] if "temperature" in x or "sharp" in x or "blend" in x]; return r

n = Both(); r = run(n); check("1a both maps from NASA, and NOAA isn't asked for either", r.code == 0 and r.asked == [] and r.b.get("via") == r.s.get("via") == "NASA" and r.b["last"] == day(1) and r.s["last"] == sday(1) and r.b["times"] == r.s["times"] == 6, (r.code, r.asked, r.b, r.s, r.out[-500:]))
check("1b the blend's file is what NOAA would have given", B["same"]("in/m_mur.csv", "src/noaa1.csv"))
check("1c nothing failed: no count, no error, no heads-up line", all(r.st[k]["fails"] == 0 and "error" not in r.st[k] and r.st[k]["via"] == "NASA" for k in ("m_mur", "m_l3s")) and r.head == [], (r.st, r.head))
n = Both(); r = run(n, keep=True); check("1d the next build: two catalog requests, no login, no NOAA, still current", n.n("cmr.") == 2 == len(n.log) and r.asked == [] and not r.b.get("stale") and not r.s.get("stale") and r.st["m_mur"]["good"] == fetch.iso() and r.head == [], (n.log, r.asked))
n = Both(blend=range(2, 9), sharp=range(2, 9)); r = run(n, copy=2, scopy=2); check("2a NOAA's copy in hand, NASA has the same newest day: NASA's, quietly", r.b.get("via") == "NASA" and r.s.get("via") == "NASA" and len(r.asked) == r.out.count("later than usual") and r.head == [], (r.b, r.asked, r.out[-300:]))
r = run(Both(blend=range(3, 10)), copy=1, blend=1); check("2b ... an older one: NOAA is asked, the chart doesn't step back", r.b["last"] == day(1) and r.asked == ["m_mur"] and "via" not in r.b and r.st["m_mur"]["fails"] == 0 and r.head == [], (r.b, r.asked))
r = run(Both(blend=range(3, 10)), copy=1); check("2c ... and NOAA fails too: our newer copy stands", r.b["last"] == day(1) and r.b.get("stale") and r.st["m_mur"]["fails"] == 1, r.b)
down = {"cmr.earthdata.nasa.gov": 503}
r = run(Both(bad=down), blend=1, sharp=1); check("3a NASA down: NOAA's maps, no failure counted, no line", r.asked == ["m_l3s", "m_mur"] and "via" not in r.b and "via" not in r.s and r.b["last"] == day(1) and all(r.st[k]["fails"] == 0 for k in ("m_mur", "m_l3s")) and r.head == [], (r.asked, r.b, r.head))
check("3b ... why is on record", "mur_nasa_error" in r.rep and "l3s_nasa_error" in r.rep)
r = run(Both(bad=down), copy=2, scopy=2); check("3c both down: the last good copies, with their line, and both reasons", r.code == 0 and r.b.get("stale") and r.s.get("stale") and len(r.head) == 2 and all("last good copy" in x for x in r.head) and "NASA" in r.st["m_mur"]["error"] and r.st["m_mur"]["fails"] == 1, (r.b, r.head, r.st["m_mur"]))
r = run(Both(bad=down), copy=2, scopy=2, age_h=73); check("3d ... and past 72 hours there's no chart, as before", r.code != 0 and not r.b["ok"], (r.code, r.b))
r = run(Both(bad=down), blend=3, copy=1, via="NASA"); check("3e NASA down, NOAA behind the copy in hand: no step back", r.b["last"] == day(1) and r.b.get("stale"), r.b)
r = run(Both(bad=down), blend=3, copy=1, via="NASA", age_h=73); check("3f ... unless that copy is past its 72 hours", r.b["last"] == day(3) and not r.b.get("stale") and "via" not in r.b, r.b)
r = run(Both(), login=False, blend=1, sharp=1); check("3g no login: NOAA", r.asked == ["m_l3s", "m_mur"] and r.b["ok"] and "via" not in r.b)
late = range(4, 11)
r = run(Both(blend=late), blend=1); check("4a NASA late, NOAA newer: NOAA's", r.asked == ["m_mur"] and "via" not in r.b and r.b["last"] == day(1) and r.st["m_mur"].get("via") is None, (r.asked, r.b))
r = run(Both(blend=late)); check("4b NASA late, NOAA fails: NASA's", r.b.get("via") == "NASA" and r.b["last"] == day(4) and r.code == 0, r.b)
r = run(Both(blend=range(3, 10)), blend=3); check("4c both the same day: NASA's", r.b.get("via") == "NASA" and r.b["last"] == day(3) and B["same"]("in/m_mur.csv", "src/noaa3.csv"), r.b)
r = run(Both(blend=range(8, 15), sharp=range(8, 15)), blend=2, sharp=2); check("4d NASA stopped a week ago: NOAA's", "via" not in r.b and "via" not in r.s and r.b["last"] == day(2) and r.s["last"] == sday(2), (r.b, r.s))
hot = lambda d: {"hot": True}
r = run(Both(kw=hot), blend=1); check("5 NASA's files wrong: refused, NOAA's", "via" not in r.b and r.b["last"] == day(1) and "out of range" in r.out, r.b)
n = Both(); r = run(n, first="0", blend=1, sharp=1); check("6a switch 0: NOAA first, NASA never asked while it answers", r.asked == ["m_l3s", "m_mur"] and not n.log and "via" not in r.b, (r.asked, n.log))
r = run(Both(), first="0", copy=3, scopy=3); check("6b ... and NASA's stands in when it fails, counted and said, as before", r.b.get("via") == r.s.get("via") == "NASA" and r.st["m_l3s"]["fails"] == 1 and len(r.head) == 1 and "NASA’s copy" in r.head[0], (r.st, r.head))
n = Both(); r = run(n, mur="0", blend=1); check("6c the blend's own switch off: that map is NOAA's alone", r.asked == ["m_mur"] and "via" not in r.b and r.s.get("via") == "NASA" and n.n("MUR") == 0, (r.asked, n.log[:3]))
r = run(Both(), copy=3, scopy=3); r = run(Both(), first="0", keep=True, blend=1, sharp=1); check("6d switched back: NOAA's again", "via" not in r.b and "via" not in r.st["m_mur"] and r.head == [], (r.b, r.head))
check("7 the login is in no output", all(x not in r.out + json.dumps(r.rep) for x in (B["PW"], "tok123")))
# the first review's cases
def aged(h, **kw):   # NASA's copies in hand, downloaded `h` hours ago, when their newest day was day 1
    run(Both()); t = fetch.NOW; fetch.NOW = heads.NOW = t + dt.timedelta(hours=h)
    try: return run(Both(bad=down), keep=True, **kw)
    finally: fetch.NOW = heads.NOW = t
r = aged(71); check("11a both down for 71 hours: the sharp map's copy from NASA lasts as long as NOAA's did", r.code == 0 and r.s.get("stale") and r.b.get("stale"), (r.code, r.s))
r = aged(74); check("11b ... and past 72 not", r.code != 0 and not r.s["ok"], (r.code, r.s))
short = lambda k: Both(blend=(k, k + 1, k + 2), sharp=(k, k + 1, k + 2))
r = run(short(1), copy=1, scopy=1, blend=1, sharp=1); check("12a NASA has three days, we hold six to the same day: not swapped for less", r.b["times"] == r.s["times"] == 6 and "via" not in r.s, (r.b, r.s))
r = run(short(1), blend=1, sharp=1); check("12b nothing in hand: NOAA's six to the same day beat NASA's three", r.b["times"] == r.s["times"] == 6, (r.b, r.s))
r = run(short(1), blend=2); check("12c the blend: NOAA's six to a day earlier beat three", r.b["times"] == 6 and r.b["last"] == day(2), r.b)
r = run(short(1)); check("12d NOAA down: three are better than none", r.b["times"] == r.s["times"] == 3 and r.code == 0, (r.b, r.s))
r = run(Both(lost=(4, 5)), age_h=73); r = run(Both(lost=(1,)), keep=True, blend=None); check("12e a short copy in hand to day 1, and day 1 now damaged: no step back", r.b["last"] == day(1), r.b)
# the second review's cases
r = run(short(1)); r = run(short(1), keep=True, blend=2, sharp=1); check("12f a blend of three days in hand, NOAA back with six to the day before: NOAA's, and no failure", r.b["ok"] and r.b["times"] == 6 and "stale" not in r.b and r.st["m_mur"]["fails"] == 0 and r.head == [], (r.b, r.st["m_mur"], r.head))
old = open("src/noaa1.csv").read()   # NOAA stalled: six days, the newest a week older
for k in range(6, 0, -1): old = old.replace(day(k)[:10], day(k + 7)[:10])
open("src/noaa8.csv", "w").write(old)
r = run(short(1)); r = run(short(1), keep=True, blend=8, sharp=1); check("12i ... but not NOAA's six from a week ago", r.b["ok"] and r.b["last"] == day(1), r.b)
r = run(short(1), keep=True, blend=8, sharp=1); check("12j ... nor on the next build", r.b["ok"] and r.b["last"] == day(1), r.b)
r = run(short(1), blend=8, sharp=1); check("12k ... nor with nothing in hand", r.b["last"] == day(1), r.b)
r = run(Both(blend=()), blend=8, sharp=1); r = run(short(1), keep=True, blend=8, sharp=1); check("12l NOAA's stalled six already in hand: NASA's three fresh days take over", r.b["last"] == day(1) and r.b.get("via") == "NASA", r.b)
r = run(Both(blend=()), blend=8, sharp=1); r = run(Both(bad=down), keep=True, sharp=1); check("12m ... and when NASA fails too, the copy in hand still stands", r.b["ok"] and r.b.get("stale") and r.code == 0, r.b)
a = short(1); r = run(a, scopy=1, blend=1, sharp=1); b = short(1); r = run(b, keep=True, blend=1, sharp=1); check("12g NASA's shorter set turned down once is not downloaded again every build", a.n("L3S") - b.n("L3S") >= 3 and r.s["times"] == 6, (a.n("L3S"), b.n("L3S"), r.s))
r = run(Both(), keep=True, sharp=1); check("12h ... and NASA's next full set for that day waits, but a newer day is taken", r.s["last"] == sday(1), r.s)
import ndbc, types
def clock(nasa=lambda feed: 999, noaa_s=25, color_s=75, buoys_s=999, first="1", ndbc_only="1"):
    """The build by a clock of its own, with fetch.get()'s real rules: NASA takes nasa(feed) seconds a map, NOAA's maps noaa_s and a water color feed color_s
    (a download that is slow, not dead; past curl's own limit it is cut), the buoys buoys_s. -> what each got, and when the settling starts"""
    T = [0.0]; real_dt = dt.datetime; Now = type("Now", (real_dt,), {"now": classmethod(lambda c, tz=None: real_dt.now(tz) + dt.timedelta(seconds=T[0]))}); real = time.monotonic, time.sleep, l3s.stand_in, ndbc.table, fetch.subprocess, fetch.settle, fetch.get; o = {"nasa": {}}
    def stand_in(*a, budget=0, src=None, **k):
        o["nasa"][src.FEED] = budget
        if budget < l3s.MIN_S: raise l3s.NasaError("no time left this build")
        T[0] += min(nasa(src.FEED), budget); raise l3s.NasaError("timed out")
    def table(cols, *a, limit=0, **k): o.setdefault("buoys", limit); T[0] += min(buoys_s, limit); raise RuntimeError("x")
    def curl(cmd, **k):
        need = noaa_s if "noaacwLEOACSPO" in cmd[-1] or "jplMUR" in cmd[-1] else color_s; m = float(cmd[cmd.index("-m") + 1]); T[0] += min(need, m); o["n"] = o.get("n", 0) + 1
        open(cmd[cmd.index("-o") + 1], "w").write("part of a file\n"); return types.SimpleNamespace(returncode=28 if need > m else 0, stderr="curl: (28) timed out" if need > m else "", stdout="")
    def settle(*a): o.setdefault("settle", T[0]); return real[5](*a)
    try:
        dt.datetime = Now; time.monotonic, time.sleep = lambda: T[0], lambda s: T.__setitem__(0, T[0] + s); l3s.stand_in, ndbc.table, fetch.settle, fetch.get = stand_in, table, settle, real_get
        fetch.subprocess = types.SimpleNamespace(run=curl); fetch.T_START = 0.0; fetch.nasa_spent[0] = 0; shutil.rmtree("in", ignore_errors=True); os.mkdir("in"); json.dump({}, open("in/status.json", "w"))
        open(polite.LOG, "w").close(); open(fetch.DEAD_FILE, "w").close()
        os.environ.update(SFC_NDBC_ONLY=ndbc_only, SFC_NASA_FIRST=first, SFC_MUR_NASA="1", SFC_L3S_NASA="1"); sys.argv = ["fetch.py"]
        with contextlib.redirect_stdout(io.StringIO()):
            try: fetch.main()
            except SystemExit: pass
    finally: dt.datetime = real_dt; time.monotonic, time.sleep, l3s.stand_in, ndbc.table, fetch.subprocess, fetch.settle, fetch.get = real; os.environ["SFC_NDBC_ONLY"] = "0"; open(fetch.DEAD_FILE, "w").close()
    return o
all_ = [clock(color_s=c, noaa_s=n, buoys_s=b, first=f) for c in (5, 60, 82, 140, 999) for n in (25, 140, 999) for b in (3, 999) for f in "10"]
check("13a whatever is slow, the settling starts 10 seconds before the 900 or sooner", max(o["settle"] for o in all_) <= 890, sorted(round(o["settle"]) for o in all_)[-5:])
check("13b ... and the buoys always got at least 100 seconds", min(o["buoys"] for o in all_) >= 100, sorted(round(o["buoys"]) for o in all_)[:5])
o = clock(noaa_s=25, buoys_s=3, color_s=5); check("13c the buoys have their 300 seconds when only NASA hangs", o["buoys"] == 300, o)
o = clock(nasa=lambda feed: 999 if feed == "m_l3s" else 5); check("14 the sharp map hanging at NASA leaves the blend time enough", o["nasa"]["m_mur"] >= 60 and o["nasa"]["m_l3s"] >= 60, o["nasa"])
o = clock(nasa=lambda feed: 5, noaa_s=5, buoys_s=3, color_s=20); check("15 an ordinary build: every water color feed asked", o["n"] >= 9 and o["settle"] < 700, o)
# the longest it can take with every server hanging: NASA's own limit twice, inside the same total as before (it only moved to the front)
check("8 NASA's limit counts from the build's start and leaves the buoys their time", fetch.nasa_budget(elapsed=0) == l3s.BUDGET_S and fetch.nasa_budget(elapsed=875) < l3s.MIN_S)
# 45 days of real posting times (NASA's catalog, read Dec 24, 2026): hours after a day began that the sharp map was there
lag = [28.9, 30.9, 29.9, 29.9, 27.9, 32.9, 42.9, 30.9, 30.9, 28.9, 28.9, 27.9, 35.0, 34.0, 27.9, 28.9, 27.9, 28.9, 28.9, 27.9, 30.9, 29.9, 31.9, 27.9, 28.9, 27.9, 30.9, 27.9, 30.9, 29.9, 30.9, 33.0, 53.9, 33.9, 33.0, 42.0, 27.9, 30.9, 28.9, 30.9, 27.9, 28.9, 31.9, 30.9, 29.9][::-1]
asks = sum(h - 12 - 24 * max(k for k in range(45) if k * 24 + lag[k] <= h) > l3s.LATE_H for h in range(60, 45 * 24)); check("9 on those days NOAA would have been asked in under 1 hour of 20", asks < (45 * 24 - 60) / 20, asks)
Y = (HERE.parent / ".github/workflows/daily.yml").read_text(); check("10 daily.yml: on unless the variable says otherwise, given to fetch.py's step", Y.count("SFC_NASA_FIRST: ${{ vars.SFC_NASA_FIRST || '1' }}") == 1)
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
