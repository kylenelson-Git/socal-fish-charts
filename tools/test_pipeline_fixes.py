#!/usr/bin/env python3
"""Pipeline fixes from the data review (Dec 15, 2026; plans/status/fixes-pipeline.md), one block per finding, written before the fixes.
Plain Python on made-up inputs: no network, no browser (the app's unpack() is run in node, outside any page).
  3 forecast_currents.py: the outer waters' windless score is its own, even when the buoy wind or NWS step fails; with too few
    outer cells it's published as missing (null), never as the mid zone's score
  4 big_export.py / make_app_data.py: the day maps (cube, scube) and history.json use a scale that holds 45 to 85 °F (t16), and
    the app's unpack() reads it (and still reads t8 and t15)
  5 model_currents.py: a radar grid kept from the last run ("reused") isn't scored; "now" is scored only against the radar's own
    newest hour with the model at that hour, else left blank, and a blank can't swap the model's now for its 24-hour mean
  6 currents.py: "now" is the newest contiguous run of hours (up to 3), stamped with the hours it really used; "day" needs 2/3 of
    the hours, with some in every quarter of the window (every phase of the tide)
  9 b_text.py: a root-mean-square number is never called a "typical miss" (the accuracy log's typical miss is a median)
(8, wind.py's fog and thunder reach, is in tools/test_wind_waves.py.)      usage: python3 tools/test_pipeline_fixes.py"""
import base64, datetime as dt, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name} {info}")
src = lambda f: (ROOT / "pipeline" / f).read_text(encoding="utf-8")

# ---------- 3. forecast_currents: the outer waters' own score ----------
import forecast_currents as FC
def run_fc(lons, noise_outer=25.0):
    """main() on a made-up 6 km record: a clean tide in the mid zone, the tide plus noise out past the near-shore box. The buoy wind
    step always fails. Returns the published score."""
    lats = np.round(np.arange(32.6, 33.21, 0.1), 2); now_h = int(dt.datetime.now(dt.timezone.utc).timestamp() // FC.H); T = FC.KEEP_DAYS * 24 + 1
    LA, LO = np.meshgrid(lats, lons, indexing="ij"); LA, LO = LA.ravel(), LO.ravel(); b = FC.coastdir.bearings(LA, LO); b = np.where(np.isfinite(b), b, 0.0)
    h0 = now_h - T + 1; hrs = (h0 + np.arange(T))[:, None]; rng = np.random.default_rng(7)
    a = 30 * np.cos(2 * np.pi * hrs / FC.TIDES[0] + LO[None, :]) + 10 * np.cos(2 * np.pi * hrs / FC.TIDES[3])
    out = LO < FC.NEAR[2]; a = a + np.where(out[None, :], rng.normal(0, noise_outer, (T, len(LA))), rng.normal(0, 1, (T, len(LA))))
    U, V = (a * np.sin(b)).astype("float32"), (a * np.cos(b)).astype("float32")
    real = FC.record, FC.buoy_wind, FC.GRIDS, FC.OUT
    def no_wind(*a_, **k_): raise RuntimeError("no buoys (test)")
    with tempfile.TemporaryDirectory() as d:
        try:
            FC.record = lambda ds, la, lo, nh: (h0, lats, np.asarray(lons), U.copy(), V.copy())
            FC.buoy_wind = no_wind; FC.GRIDS = [("6 km", "test", (30.3, 34.5), (-120.6, -115.8))]; FC.OUT = os.path.join(d, "curfc.json")
            FC.main(); return json.load(open(FC.OUT))["score"], int(out.sum())
        finally:
            FC.record, FC.buoy_wind, FC.GRIDS, FC.OUT = real
sc, n_out = run_fc(np.round(np.arange(-119.3, -117.49, 0.1), 2))
check("3 outer score: published although the buoy wind step failed", "outer" in sc and sc["outer"], sc.get("outer"))
check("3 outer score: its own, not the mid zone's", sc.get("outer") != sc.get("mid") and "12" in (sc.get("outer") or {}) and sc["outer"]["12"]["n"] != sc["mid"]["12"]["n"],
      {k: (sc.get(k) or {}).get("12") for k in ("mid", "outer")})
check("3 outer score: the noisier outer water scores lower than the clean mid zone", (sc.get("outer") or {}).get("12", {}).get("dir", 999) < sc["mid"]["12"]["dir"],
      {k: (sc.get(k) or {}).get("12") for k in ("mid", "outer")})
sc2, n_out2 = run_fc(np.round(np.arange(-118.8, -117.49, 0.1), 2))
check(f"3 outer score: too few outer cells ({n_out2}) -> published as missing (null), not mid's", "outer" in sc2 and sc2["outer"] is None, sc2.get("outer"))
app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
m = re.search(r"function fcSure\(zone, lead\) \{[\s\S]*?\n\}", app)
check("3 app: fcSure() doesn't borrow mid's score when the file marks outer missing (null)", m and "FC.score[zone] || FC.score.mid" not in m.group(0) and "!== undefined" in m.group(0), m and m.group(0)[:300])

# ---------- 4. the day maps' temperature scale ----------
bx = src("big_export.py"); ns = {"np": np, "base64": base64}
exec(re.search(r"^_b64 = .*$", bx, re.M).group(0), ns)
t16 = re.search(r"^def T16\(A\):(?:.*\n)+?(?=def )", bx, re.M)
check("4 big_export has a T16 packer", t16 is not None)
if t16:
    exec(t16.group(0), ns); vals = np.array([44.0, 45.0, 47.3, 50.0, 54.9, 64.44, 80.4, 82.0, 85.6, 90.0, np.nan])
    kind, b = ns["T16"](vals).split(":", 1); v = np.frombuffer(base64.b64decode(b), "u1"); back = np.where(v == 255, np.nan, 45 + 0.16 * v)
    check("4 T16 is labelled t16", kind == "t16", kind)
    check("4 T16 round trip: 50 °F comes back as 50 within 0.08", abs(back[3] - 50.0) <= 0.0801, back[3])
    check("4 T16 round trip: 82 °F comes back as 82 within 0.08", abs(back[7] - 82.0) <= 0.0801, back[7])
    check("4 T16 round trip: 45 to 85.6 °F all within 0.08", np.all(np.abs(back[1:9] - vals[1:9]) <= 0.0801), list(np.round(back[1:9] - vals[1:9], 3)))
    check("4 T16: blank stays blank, outside pins to the ends", v[-1] == 255 and back[0] == 45.0 and abs(back[9] - (45 + 0.16 * 254)) < 1e-9, (v[-1], back[0], back[9]))
check("4 big_export: the day maps (cube, scube) use T16", re.search(r'out\["cube"\] = \[T16\(', bx) and re.search(r'out\["scube"\] = \[T16\(', bx))
mk = src("make_app_data.py"); ns2 = {"np": np, "base64": base64}
fill = re.search(r"^def fill\(sharp, blend\):(?:.*\n)+?(?=\S)", mk, re.M); exec(fill.group(0), ns2)
if t16:
    s16, b16 = ns["T16"](np.array([50.0, np.nan, 82.0, np.nan])), ns["T16"](np.array([51.0, 52.0, 81.0, np.nan]))
    t, clear = ns2["fill"](s16, b16); vv = np.frombuffer(base64.b64decode(t.split(":", 1)[1]), "u1")
    check("4 history fill keeps the t16 label and values", t.startswith("t16:") and abs(45 + 0.16 * vv[0] - 50) <= .081 and abs(45 + 0.16 * vv[1] - 52) <= .081 and vv[3] == 255, (t[:4], list(vv)))
check("4 history.json says its scale", re.search(r'hist = \{"v": 2, "scale": "t16"', mk) is not None)
node = shutil.which("node")
if node:
    fn = re.search(r"^function unpack\(s\) \{[\s\S]*?\n\}", app, re.M).group(0)
    enc = lambda tag, vs: tag + ":" + base64.b64encode(bytes(vs)).decode()
    js = fn + "\nconsole.log(JSON.stringify([" + ",".join(f"Array.from(unpack('{enc(t_, vs)}'))" for t_, vs in
                                                     (("t16", [31, 231, 255, 0, 254]), ("t15", [0, 100, 255]), ("t8", [0, 100, 255]))) + "]))"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f: f.write(js)
    try: r = json.loads(subprocess.run([node, f.name], capture_output=True, text=True, timeout=60).stdout)
    except Exception as e: r = [[], [], []]; print(e)  # noqa: BLE001
    finally: os.unlink(f.name)
    check("4 app unpack() reads t16 (hundredths of °F: 4500 + 16 v; 255 blank)", r[0] == [4996, 8196, -9999, 4500, 8564], r[0])
    check("4 app unpack() still reads t15 and t8 (an old cached file)", r[1] == [5000, 6500, -9999] and r[2] == [5500, 6500, -9999], r[1:])
else: print("SKIP app unpack(): no node on this machine")

# ---------- 5. model_currents: the honesty check at the radar's own hours ----------
import model_currents as MC
from currents import pack
def radar_grid(name, nowEnd, ru, rv, reused=False):   # a radar grid over the model's outer waters, every cell the same current (m/s)
    lat0, lon0, ny, nx = 32.3, -119.6, 6, 8; n = ny * nx
    g = {"name": name, "lat0": lat0, "lon0": lon0, "dlat": 0.05, "dlon": 0.0625, "ny": ny, "nx": nx, "nowEnd": nowEnd,
         "nu": pack(np.full(n, ru)), "nv": pack(np.full(n, rv)), "du": pack(np.full(n, ru)), "dv": pack(np.full(n, rv))}
    return {**g, "reused": True} if reused else g
F = lambda u, v: (np.full((MC.NY, MC.NX), u), np.full((MC.NY, MC.NX), v))
check("5 model_currents has qc()", hasattr(MC, "qc"))
if hasattr(MC, "qc"):
    rend = dt.datetime(2026, 12, 15, 6, tzinfo=dt.timezone.utc)
    # currents run up the coast (NW, -.2 E / +.2 N m/s) or down it. The radar (kept from yesterday) runs one way; the model's latest hours run the other way, its 24-hour mean the radar's way
    stale = [radar_grid("6 km", "2026-12-14T06:00Z", -.2, .2, reused=True)]
    q = MC.qc(stale, None, None, None, *F(-.2, .2))
    check("5 reused radar: agreeNow is blank (null), not scored against a stale picture", q["agreeNow"] is None and q["nNow"] == 0, q)
    check("5 reused radar: a blank 'now' can't swap in the 24-hour mean", q["dayNow"] is False, q)
    check("5 reused radar: the stale grid isn't scored for 'day' either", q["agreeDay"] is None and q["nDay"] == 0, q)
    fresh = [radar_grid("6 km", "2026-12-15T06:00Z", -.2, .2)]
    q = MC.qc(fresh, rend, *F(-.2, .2), *F(.2, -.2))
    check("5 fresh radar: scored against the model at the radar's own hour", q["agreeNow"] == 1.0 and q["nNow"] > 30, q)
    q = MC.qc(fresh, rend, None, None, *F(-.2, .2))
    check("5 fresh radar, model doesn't have the radar's hour: now left blank", q["agreeNow"] is None and q["dayNow"] is False, q)
    q = MC.qc(fresh, rend, *F(.2, -.2), *F(-.2, .2))
    check("5 fresh radar: the 24-hour mean still wins when it matched the radar's hour better", q["dayNow"] is True and q["agreeNow"] == 1.0, q)

# ---------- 6. currents: "now" from contiguous hours; "day" spread over the tide ----------
import currents as CU
def frame(hours_cov, cells_hours=None, drop_rows=()):
    """25 hourly maps on a 4x4 grid (times as text, as the CSV and NDBC readers give them), every cell 0.1 m/s east; hours not in hours_cov are blank (rows present, NaN) or, in drop_rows,
    missing altogether. cells_hours: {cell index: hours that cell has} overrides for single cells."""
    t0 = pd.Timestamp("2026-12-15T00:00Z"); rows = []
    for h in range(25):
        if h in drop_rows: continue
        for j in range(4):
            for i in range(4):
                c = j * 4 + i; on = h in (cells_hours[c] if cells_hours and c in cells_hours else hours_cov)
                rows.append(((t0 + pd.Timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"), 32.0 + .05 * j, -119.0 + .05 * i, .1 if on else np.nan, .0 if on else np.nan))
    return pd.DataFrame(rows, columns=["time", "latitude", "longitude", "water_u", "water_v"])
unpk = lambda s: np.frombuffer(base64.b64decode(s.split(":", 1)[1]), np.int8)
g = CU.grid("t", frame([h for h in range(25) if h != 22]))
check("6 now: a blank hour 22 -> the newest contiguous run, hours 23-24 (2 hours, said so)", g["nowHours"] == 2 and g.get("nowStart") == "2026-12-15T23:00Z" and g["nowEnd"] == "2026-12-16T00:00Z", (g["nowHours"], g.get("nowStart"), g["nowEnd"]))
g = CU.grid("t", frame([h for h in range(25) if h != 23], drop_rows=(23,)))
check("6 now: hour 23 missing from the data altogether -> only hour 24 (1 hour)", g["nowHours"] == 1 and g.get("nowStart") == g["nowEnd"] == "2026-12-16T00:00Z", (g["nowHours"], g.get("nowStart"), g["nowEnd"]))
check("6 now: one hour is still a reading (cells kept)", g["cellsNow"] == 16, g["cellsNow"])
g = CU.grid("t", frame(list(range(25))))
check("6 now: all hours -> the newest 3, 22 to 24", g["nowHours"] == 3 and g.get("nowStart") == "2026-12-15T22:00Z", (g["nowHours"], g.get("nowStart")))
spread17 = [0] + [h for h in range(25) if h % 3]   # 17 of 25 hours, in every quarter
du = unpk(CU.grid("t", frame(list(range(25)), {0: list(range(0, 13)), 1: list(range(7, 25)), 2: spread17, 3: spread17[1:]}))["du"])
check("6 day: 13 hours, all in the first half of the day, isn't a day's drift", du[0] == -128, list(du[:5]))
check("6 day: 18 hours with none in the first quarter (hours 0-6) (a tide phase never seen) isn't either", du[1] == -128, list(du[:5]))
check("6 day: 17 of 25 hours (2/3) spread through the day counts", du[2] != -128, list(du[:5]))
check("6 day: 16 of 25 hours, under 2/3, doesn't", du[3] == -128, list(du[:5]))
check("6 day: a cell with every hour counts", du[4] != -128, list(du[:5]))

# ---------- 9. b_text: the words match the statistic ----------
bt = src("b_text.py")
bad = [m_.group(0) for m_ in re.finditer(r"\{[^{}]*(?:\['rms'\]|\['loo'\]|\['looBy'\]|\[\"looBy\"\]|rep\['looBy'\])[^{}]*\}[^{}\n]{0,40}typical", bt)]
check("9 b_text: no root-mean-square number is called 'typical'", not bad, bad)
check("9 b_text: says what the number is, in plain words", "root-mean-square" in bt)
app = (ROOT / "web" / "app.js").read_text(encoding="utf-8") if isinstance(ROOT, Path) else open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
check("9 app: the Accuracy check line never calls the hidden-buoy root-mean-square a typical miss", not re.search(r"st\.loo\.toFixed\(2\)\}°F typical", app) and "root-mean-square miss" in app)

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
