"""Past currents (pipeline/past_currents.py -> data/pastcur.json, check.py's rules for it): measured days only, blank where the radar was, no
request to NOAA.   python3 tools/test_past_currents.py"""
import base64, datetime as dt, json, os, pathlib, sys, tempfile, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); os.chdir(ROOT / "pipeline")
import numpy as np
import check, past_currents as PC, lanes   # noqa: E402
ok = bad = 0
def t(name, cond, more=""):
    global ok, bad
    if cond: ok += 1
    else: bad += 1; print("FAIL", name, more)
def no_net(*a, **k): raise AssertionError("asked the network")
urllib.request.urlopen = no_net

NOW = int(dt.datetime(2026, 12, 11, 20, tzinfo=dt.timezone.utc).timestamp() // 3600)   # Fri Dec 11, noon Pacific
un = lambda s, g: np.frombuffer(base64.b64decode(s[3:]), "int8").reshape(g["ny"], g["nx"])
def rec(u=20.0, v=-10.0, hours=300, end=NOW - 3, ny=12, nx=14):
    U = np.full((hours, ny, nx), u, "float32"); V = np.full((hours, ny, nx), v, "float32")
    return end - hours + 1, 32.4 + .018 * np.arange(ny), -118.7 + .0208 * np.arange(nx), U, V
def run(edit=None, now=NOW, **k):
    h0, la, lo, U, V = rec(**k)
    if edit: edit(U, V, h0)
    got = PC.maps("2 km", h0, la, lo, U, V, now); return got and got[1]

g = run()
t("five Pacific days back, from midnight", g["h"][0] >= PC.first_hour(NOW) and g["h"][0] - PC.first_hour(NOW) < 3 and dt.datetime.fromtimestamp(PC.first_hour(NOW) * 3600, PC.PT).strftime("%a %d %H") == "Sun 06 00", g["h"][:2])
t("every third hour, in order", all(b - a == 3 for a, b in zip(g["h"], g["h"][1:])) and all(h % 3 == 0 for h in g["h"]))
t("the last map has the hour after it on file", g["h"][-1] + 1 <= NOW - 3 and NOW - 3 - g["h"][-1] <= 3, (g["h"][-1], NOW))
t("cm/s, east then north", (un(g["u"][5], g) == 20).all() and (un(g["v"][5], g) == -10).all())

H = g["h"][10]
def ramp(U, V, h0): k = H - h0; U[k - 1], U[k], U[k + 1] = 10, 20, 36
r = run(ramp); t("the average of the hour and its neighbors", (un(r["u"][10], r) == 22).all(), un(r["u"][10], r)[0, 0])
def one(U, V, h0): k = H - h0; U[k - 1:k + 1, 3, 3] = np.nan; V[k - 1:k + 1, 3, 3] = np.nan; U[k, 5, 5] = np.nan; V[k, 5, 5] = np.nan
r = run(one); f = un(r["u"][10], r); t("a cell needs two of the three hours; with fewer it stays blank", f[3, 3] == -128 and f[5, 5] == 20 and f[0, 0] == 20, (f[3, 3], f[5, 5]))
def gone(U, V, h0): k = H - h0; U[k] = np.nan; V[k] = np.nan
r = run(gone); t("an hour the radar missed has no map, and the others stay", H not in r["h"] and H - 3 in r["h"] and H + 3 in r["h"])
def thin(U, V, h0): k = H - h0; U[k, 1:] = np.nan; V[k, 1:] = np.nan
r = run(thin); t("an hour with a sliver of its coverage has no map", H not in r["h"])
def wild(U, V, h0): k = H - h0; U[k - 1:k + 2, 6, 6] = 100; U[k - 1:k + 2, 2, 2] = 127; V[k - 1:k + 2, 2, 2] = 60
r = run(wild); f = un(r["u"][10], r); t("wild and too-fast readings are dropped, as in the Now map", f[6, 6] == -128 and f[2, 2] == -128 and f[8, 8] == 20, (f[6, 6], f[2, 2]))
t("a stopped radar: nothing rather than old days", run(end=NOW - 19) is None and run(end=NOW - 17) is not None)
t("an empty record: nothing", run(lambda U, V, h0: (U.fill(np.nan), V.fill(np.nan))) is None)
t("a short record gives the days it has", run(hours=30)["h"][0] >= NOW - 3 - 29)
fall = int(dt.datetime(2026, 11, 3, 20, tzinfo=dt.timezone.utc).timestamp() // 3600)   # the clocks changed on Nov 1
t("across the clock change the days still start at Pacific midnight", dt.datetime.fromtimestamp(PC.first_hour(fall) * 3600, PC.PT).strftime("%b %d %H") == "Oct 29 00")

# the whole run: from the kept record, one grid missing, and an old file never left under this run's name
with tempfile.TemporaryDirectory() as d:
    real = PC.IN, PC.OUT; PC.IN, PC.OUT = d, os.path.join(d, "out", "pastcur.json")
    try:
        os.makedirs(os.path.join(d, "out")); open(PC.OUT, "w").write("old"); PC.main(NOW)
        t("no record at all: no file, and the old one is gone", not os.path.exists(PC.OUT))
        def put(ds, **k):
            h0, la, lo, U, V = rec(**k); q = lambda x: x.reshape(len(x), -1).astype("int8")
            np.savez_compressed(os.path.join(d, f"hfr_{ds}.npz"), h0=h0, lat=la, lon=lo, u=q(U), v=q(V))
        put("ucsdHfrW6", ny=40, nx=40); PC.main(NOW); j = json.load(open(PC.OUT))
        t("one grid missing: the other still goes", [x["name"] for x in j["grids"]] == ["6 km"] and j["newest"] == NOW - 3 and j["v"] == 1)
        put("ucsdHfrW2", ny=40, nx=40); PC.main(NOW); j = json.load(open(PC.OUT))
        t("both grids, from the record the forecast keeps", [x["name"] for x in j["grids"]] == ["2 km", "6 km"])
    finally: PC.IN, PC.OUT = real

# the publish gate
import time
real = time.time; time.time = lambda: NOW * 3600.0
try:
    t("check: a good file passes", check.check_pastcur(j) == [], check.check_pastcur(j))
    def spoil(f): x = json.loads(json.dumps(j)); f(x); return check.check_pastcur(x)
    t("check: a cut-off map fails", spoil(lambda x: x["grids"][0]["u"].__setitem__(3, x["grids"][0]["u"][3][:200])))
    t("check: maps and hours that don't match fail", spoil(lambda x: x["grids"][0]["h"].pop()))
    t("check: hours out of order fail", spoil(lambda x: x["grids"][0]["h"].reverse()))
    t("check: an hour ahead of now fails", spoil(lambda x: x["grids"][1]["h"].__setitem__(-1, NOW + 2)))
    t("check: an hour from before the window fails", spoil(lambda x: x["grids"][1]["h"].__setitem__(0, NOW - 24 * 8)))
    t("check: no grids fails", spoil(lambda x: x["grids"].clear()))
    t("check: the wrong format fails", spoil(lambda x: x.update(v=2)))
    t("check: blank everywhere fails", spoil(lambda x: [g.update(u=[PC.currents.pack(np.full((g["ny"], g["nx"]), np.nan))] * len(g["h"]), v=[PC.currents.pack(np.full((g["ny"], g["nx"]), np.nan))] * len(g["h"])) for g in x["grids"]]))
    time.time = lambda: (NOW + 22) * 3600.0
    t("check: too old for a new build, and still fine as the live copy", check.check_pastcur(j) and not check.check_pastcur(j, live=True))
    time.time = lambda: (NOW + 60) * 3600.0; t("check: a live copy two days old is out", check.check_pastcur(j, live=True))
finally: time.time = real
yml = (ROOT / ".github/workflows/daily.yml").read_text()
t("the build runs it after the forecast has saved the record", 0 < yml.find("python3 forecast_currents.py") < yml.find("python3 past_currents.py"))
t("a buoys-only run carries it from the live site", "pastcur.json" in lanes.CARRY["quick"] and "pastcur.json" not in lanes.CARRY["hourly"])
print(f"{ok} passed, {bad} failed"); sys.exit(1 if bad else 0)
