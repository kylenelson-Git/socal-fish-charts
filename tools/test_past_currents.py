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

# plans/radar-late-reading.md: a radar grid whose own read failed is rebuilt from the record the forecast step saved, when that is newer
import contextlib, io   # noqa: E402
stamp = lambda h: dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
CROP = {"ucsdHfrW2": ("2 km", check.RADAR_CROPS["2 km"]), "ucsdHfrW6": ("6 km", check.RADAR_CROPS["6 km"])}
os.environ["SFC_NDBC_ONLY"] = "1"   # as the build runs: the buoy center is the record's only source
def rows(end, u=20, v=-10, hours=60, ds="ucsdHfrW6"):
    _, (nx, ny, la, lo, dy, dx) = CROP[ds]; U = np.full((hours, ny, nx), u, "int8"); V = np.full((hours, ny, nx), v, "int8")
    return end - hours + 1, la + dy * np.arange(ny), lo + dx * np.arange(nx), U, V
def as_read(ds, end, **k):   # the grid currents.py makes from a download of those hours
    import pandas as pd
    h0, la, lo, U, V = rows(end, hours=25, ds=ds, **k); T, J, I = (x.ravel() for x in np.meshgrid(np.arange(25), np.arange(len(la)), np.arange(len(lo)), indexing="ij"))
    ts = np.array([dt.datetime.fromtimestamp((h0 + i) * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(25)])
    with contextlib.redirect_stdout(io.StringIO()):
        return {**PC.currents.grid(CROP[ds][0], pd.DataFrame({"time": ts[T], "latitude": la[J], "longitude": lo[I], "water_u": U.ravel() / 100, "water_v": V.ravel() / 100})), "src": "dods.ndbc.noaa.gov"}
MODEL = {"name": "model", "model": True, "nowEnd": stamp(NOW - 8), "nu": "i8:AAAA"}
with tempfile.TemporaryDirectory() as d:
    real = PC.IN, PC.OUT, time.time, check.NOW; PC.IN, PC.OUT = d, os.path.join(d, "out", "pastcur.json"); CUR = os.path.join(d, "out", "currents.json"); os.makedirs(os.path.join(d, "out"))
    time.time = lambda: NOW * 3600.0; check.NOW = dt.datetime.fromtimestamp(NOW * 3600, dt.timezone.utc)
    try:
        def keep(ds, end, edit=None, got=(5, 0), miss=(), at=NOW * 3600, cut=0, **k):   # got: the hours a reply held this run, back from the end; at: when it was saved
            h0, la, lo, U, V = rows(end, ds=ds, **k); la = la[cut:]; U, V = U[:, cut:], V[:, cut:]
            if edit: edit(U, V)
            marks = {} if got is None else {"got": [end - k for k in range(got[0], got[1] - 1, -1) if k not in miss], "at": at}
            if got is not None:   # the map's 25 hours to the newest one held, in full (go() adds which map they go with)
                last = end - got[1]; hrs = np.arange(last - 24, last + 1); x = np.stack([U.reshape(len(U), -1), V.reshape(len(V), -1)], 1)[hrs - h0]
                marks |= {"map_hours": hrs, "map_uv": np.where(x == -128, np.nan, x / 100.0)}
            np.savez_compressed(os.path.join(d, f"hfr_{ds}.npz"), h0=h0, lat=la, lon=lo, u=U.reshape(len(U), -1), v=V.reshape(len(V), -1), **marks)
        def go(grids, **k):   # currents.json as the readings step left it -> as it goes out
            raw = json.dumps({"v": 1, "built": stamp(NOW), "source": "NOAA/Scripps HF radar (IOOS HFRNet) via the last good copy", "coast": {"x": 1}, "grids": grids}); open(CUR, "w").write(raw)
            for ds in CROP:
                try:
                    with np.load(os.path.join(d, f"hfr_{ds}.npz")) as z: kept = dict(z)
                except Exception: continue   # (a record that can't be read, or none)
                if "got" in kept: np.savez_compressed(os.path.join(d, f"hfr_{ds}.npz"), **{**kept, "map_run": PC.fc.map_run(CUR)})
            with contextlib.redirect_stdout(io.StringIO()) as say: PC.main(NOW)
            out = open(CUR).read(); return json.loads(out), out == raw, say.getvalue()
        near, old6 = as_read("ucsdHfrW2", NOW - 3), {**as_read("ucsdHfrW6", NOW - 8, u=5, v=5), "reused": True}
        keep("ucsdHfrW2", NOW - 2, u=33); keep("ucsdHfrW6", NOW - 3)
        j, _, say = go([near, old6, MODEL]); six = next(x for x in j["grids"] if x["name"] == "6 km")
        t("late: a grid whose read failed takes the newer hours the forecast saved", six["nowEnd"] == stamp(NOW - 3) and "reused" not in six, (six["nowEnd"], six.get("reused")))
        t("late: the very grid a download of those hours would have made", six == as_read("ucsdHfrW6", NOW - 3), [k for k in six if six[k] != as_read("ucsdHfrW6", NOW - 3).get(k)])
        t("late: the log says which hours went out", "6 km" in say and stamp(NOW - 8) in say and stamp(NOW - 3) in say and "record" in say, say)
        t("late: a grid read fresh this run stays, though the record is newer (an hour may have been taken back)", next(x for x in j["grids"] if x["name"] == "2 km") == near)
        t("late: the model, the coast and the order stay", [x["name"] for x in j["grids"]] == ["2 km", "6 km", "model"] and j["grids"][2] == MODEL and j["coast"] == {"x": 1} and j["v"] == 1)
        t("late: the credit names where it came from, not the last copy", j["source"] == "NOAA/Scripps HF radar (IOOS HFRNet) via NOAA NDBC THREDDS", j["source"])
        t("late: the publish check takes it as a fresh grid", check.check_currents({**j, "grids": j["grids"][:2]}) == [], check.check_currents({**j, "grids": j["grids"][:2]}))
        t("late: the past days are still made", os.path.exists(PC.OUT))
        j, _, _ = go([{**near, "nowEnd": stamp(NOW - 9), "reused": True, "keptNewer": True, "freshEnd": stamp(NOW - 11)}, old6])
        t("late: both at once, and nothing left of an older copy's marks", [x["nowEnd"] for x in j["grids"]] == [stamp(NOW - 2), stamp(NOW - 3)] and not any(k in x for x in j["grids"] for k in ("reused", "keptNewer", "freshEnd")), [(x["nowEnd"], x.get("reused")) for x in j["grids"]])
        j, _, _ = go([near, MODEL]); t("late: a grid left out for want of a copy comes back, before the model", [x["name"] for x in j["grids"]] == ["2 km", "6 km", "model"], [x["name"] for x in j["grids"]])
        j, _, _ = go([old6]); t("late: and the near-shore one goes first", [x["name"] for x in j["grids"]] == ["2 km", "6 km"], [x["name"] for x in j["grids"]])
        same6 = {**as_read("ucsdHfrW6", NOW - 3, u=5), "reused": True}
        t("late: the same hour changes nothing, to the byte", go([near, same6])[1])
        t("late: an older record changes nothing", go([near, {**same6, "nowEnd": stamp(NOW - 2)}])[1])
        late6 = {**old6, "nowEnd": stamp(NOW - 20)}
        keep("ucsdHfrW6", NOW - 11); t("late: hours that could pass the publish check's 12-hour limit before it runs aren't brought in", go([near, late6])[1])
        keep("ucsdHfrW6", NOW - 10); j, _, _ = go([near, late6]); t("late: ten hours old still is", j["grids"][1]["nowEnd"] == stamp(NOW - 10), j["grids"][1]["nowEnd"])
        # an hour nobody confirmed this run may have been taken back by quality control since it was saved
        keep("ucsdHfrW6", NOW - 3, got=None); t("late: a record that doesn't say what this run read changes nothing", go([near, old6])[1])
        keep("ucsdHfrW6", NOW - 3, at=NOW * 3600 - 1); t("late: nor one saved by an earlier run", go([near, old6])[1])
        keep("ucsdHfrW6", NOW - 3, got=(8, 1)); j, _, _ = go([near, old6]); t("late: hours past the ones a reply held this run are left off, and the ones it held are used", j["grids"][1]["nowEnd"] == stamp(NOW - 4) and j["grids"][1]["dayEnd"] == stamp(NOW - 4), j["grids"][1]["nowEnd"])
        keep("ucsdHfrW6", NOW - 3, miss=(1,)); t("late: nor an average with an hour nobody confirmed in it", go([near, old6])[1])
        keep("ucsdHfrW6", NOW - 3, got=(2, 0)); t("late: the three hours of the average are enough", go([near, old6])[0]["grids"][1]["nowEnd"] == stamp(NOW - 3))
        def few(U, V): U[:, :, 10:] = -128; V[:, :, 10:] = -128; U[:, 1:] = -128; V[:, 1:] = -128
        keep("ucsdHfrW6", NOW - 3, few); os.rename(os.path.join(d, "hfr_ucsdHfrW2.npz"), os.path.join(d, "x")); t("late: nor a map that would cost the whole file its publish check", go([old6])[1]); os.rename(os.path.join(d, "x"), os.path.join(d, "hfr_ucsdHfrW2.npz"))
        def blank(U, V): U[-6:] = -128; V[-6:] = -128
        keep("ucsdHfrW6", NOW - 1, blank); t("late: nor an hour from before the ones it held", go([near, {**old6, "nowEnd": stamp(NOW - 9)}])[1])
        keep("ucsdHfrW6", NOW - 3, cut=1); t("late: nor a map the publish check would refuse", go([near, old6])[1])
        keep("ucsdHfrW6", NOW + 1); t("late: nor an hour ahead of the clock", go([near, old6])[1])
        def thin(U, V): U[-1, 1:] = -128; V[-1, 1:] = -128
        keep("ucsdHfrW6", NOW - 3, thin); j, _, _ = go([near, old6]); t("late: an hour with a sliver of coverage isn't the newest", j["grids"][1]["nowEnd"] == stamp(NOW - 4), j["grids"][1]["nowEnd"])
        keep("ucsdHfrW6", NOW - 3, lambda U, V: (U.fill(-128), V.fill(-128))); t("late: an empty record changes nothing", go([near, old6])[1])
        open(os.path.join(d, "hfr_ucsdHfrW6.npz"), "w").write("no"); _, same, _ = go([near, old6]); t("late: nor one that can't be read, and the past days go on with the other grid", same and [x["name"] for x in json.load(open(PC.OUT))["grids"]] == ["2 km"])
        j, _, _ = go([{**near, "nowEnd": stamp(NOW - 9), "reused": True}, old6]); t("late: one bad record doesn't cost the other grid", [x["nowEnd"] for x in j["grids"]] == [stamp(NOW - 2), stamp(NOW - 8)], [x["nowEnd"] for x in j["grids"]])
        os.rename(os.path.join(d, "hfr_ucsdHfrW2.npz"), os.path.join(d, "x")); keep("ucsdHfrW6", NOW - 3); open(os.path.join(d, "hfr_ucsdHfrW2.npz"), "w").write("no")
        j, _, _ = go([{**near, "reused": True}, old6]); t("late: whichever of the two it is", j["grids"][1]["nowEnd"] == stamp(NOW - 3), j["grids"][1]["nowEnd"]); os.replace(os.path.join(d, "x"), os.path.join(d, "hfr_ucsdHfrW2.npz"))
        def full(*a): raise OSError("no space left")
        rep, os.replace = os.replace, full; _, same, _ = go([near, old6]); os.replace = rep
        t("late: a write that fails leaves the file whole, and no scrap", same and sorted(os.listdir(os.path.join(d, "out"))) == ["currents.json", "pastcur.json"], os.listdir(os.path.join(d, "out")))
        os.environ["SFC_NDBC_ONLY"] = "0"; j, _, _ = go([near, old6]); os.environ["SFC_NDBC_ONLY"] = "1"
        t("late: with more than one source the credit doesn't guess which", j["source"] == "NOAA/Scripps HF radar (IOOS HFRNet)" and "src" not in j["grids"][1], j["source"])
        keep("ucsdHfrW6", NOW - 3); open(CUR, "w").write("{cut"); os.remove(PC.OUT)
        with contextlib.redirect_stdout(io.StringIO()): PC.main(NOW)
        t("late: a file that can't be read is left alone, and the past days are made", open(CUR).read() == "{cut" and os.path.exists(PC.OUT))
        os.remove(CUR)
        with contextlib.redirect_stdout(io.StringIO()): PC.main(NOW)
        t("late: no readings file: none is made up", not os.path.exists(CUR)); t("late: nothing else is left behind", sorted(os.listdir(os.path.join(d, "out"))) == ["pastcur.json"], os.listdir(os.path.join(d, "out")))
    finally: PC.IN, PC.OUT, time.time, check.NOW = real

yml = (ROOT / ".github/workflows/daily.yml").read_text()
t("the build runs it after the forecast has saved the record", 0 < yml.find("python3 forecast_currents.py") < yml.find("python3 past_currents.py"))
t("a buoys-only run carries it from the live site", "pastcur.json" in lanes.CARRY["quick"] and "pastcur.json" not in lanes.CARRY["hourly"])
print(f"{ok} passed, {bad} failed"); sys.exit(1 if bad else 0)
