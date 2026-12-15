#!/usr/bin/env python3
"""Pipeline fixes from the data review (Dec 15, 2026; plans/status/fixes-pipeline.md), one block per finding, written before the fixes.
Plain Python on made-up inputs: no network, no browser (the app's unpack() is run in node, outside any page).
  3 forecast_currents.py: the outer waters' windless score is its own, even when the buoy wind or NWS step fails; with too few
    outer cells it's published as missing (null), never as the mid zone's score
  4 big_export.py / make_app_data.py: the day maps (cube, scube) and history.json add a scale that holds 45 to 85 °F (t16) under NEW
    keys (cube16, scube16, each history day's "t16"), keeping the old t8 maps under the old keys exactly as before, so an app from
    before this change (no t16 in its unpack(), e.g. an installed iPhone build) still reads 55-80.4 °F; the new app prefers t16
    (review follow-up), and its unpack() reads t16 (and still reads t8 and t15)
  5 model_currents.py: a radar grid kept from the last run ("reused") isn't scored; "now" is scored only against the radar's own
    newest hour with the model at that hour, else left blank, and a blank can't swap the model's now for its 24-hour mean
  6 currents.py: "now" is the newest contiguous run of hours (up to 3), stamped with the hours it really used; "day" needs, per cell,
    2/3 of the hours and covered hours spanning at least 18 hours first to last (review follow-up: not "every quarter", which blanked
    a whole grid's drift when a radar outage covered one quarter); the app says how many hours "now" is (last hour / 2 / 3 hours),
    and model_currents.py stamps nowHours with the hours it really averaged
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
# The deploy gate runs these tests on minified code (run_gate.py --minified): the checks that read app.js's source text run on the source only (the Tests workflow).
MINI = app.count("\n") < 500
if MINI: print("note: app.js is minified here; the source-text checks of app.js run in the Tests workflow")
m = None if MINI else re.search(r"function fcSure\(zone, lead\) \{[\s\S]*?\n\}", app)
if not MINI: check("3 app: fcSure() doesn't borrow mid's score when the file marks outer missing (null)", m and "FC.score[zone] || FC.score.mid" not in m.group(0) and "!== undefined" in m.group(0), m and m.group(0)[:300])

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
exec(re.search(r"^def T\(A\):(?:.*\n)+?(?=def )", bx, re.M).group(0), ns)
# review follow-up (HIGH): an app from before this branch has no t16 in unpack() and would read t16 bytes as chlorophyll (-20 to 22 °F),
# and the iPhone app keeps its own app.js while reading the live site's data. So the old keys keep the old t8 maps, and t16 goes out
# under new keys, the way "temp"/"temp15" went out in v0.18.4.
check("4 big_export: the day maps under the old keys (cube, scube) stay t8 (T), as before", re.search(r'out\["cube"\] = \[T\(cube\[k\]\)', bx) and re.search(r'out\["scube"\] = \[T\(SC\[k\]\)', bx))
check("4 big_export: the t16 day maps go out under new keys (cube16, scube16)", re.search(r'out\["cube16"\] = \[T16\(cube\[k\]\)', bx) and re.search(r'out\["scube16"\] = \[T16\(SC\[k\]\)', bx))
check("4 big_export: data.json's key order lists cube16 and scube16", re.search(r'"cube16"', bx[bx.find("order = "):]) and re.search(r'"scube16"', bx[bx.find("order = "):]))
mk = src("make_app_data.py"); ns2 = {"np": np, "base64": base64}
fill = re.search(r"^def fill\(sharp, blend\):(?:.*\n)+?(?=\S)", mk, re.M); exec(fill.group(0), ns2)
if t16:
    s16, b16 = ns["T16"](np.array([50.0, np.nan, 82.0, np.nan])), ns["T16"](np.array([51.0, 52.0, 81.0, np.nan]))
    t, clear = ns2["fill"](s16, b16); vv = np.frombuffer(base64.b64decode(t.split(":", 1)[1]), "u1")
    check("4 history fill keeps the t16 label and values", t.startswith("t16:") and abs(45 + 0.16 * vv[0] - 50) <= .081 and abs(45 + 0.16 * vv[1] - 52) <= .081 and vv[3] == 255, (t[:4], list(vv)))
hd = re.search(r"^def history_days\(D\):(?:.*\n)+?(?=\S)", mk, re.M)
check("4 make_app_data has history_days(D)", hd is not None)
if hd and t16:
    exec(hd.group(0), ns2)
    # two days of made-up maps; the sharp map has clouds (NaN) where the blend fills in. Water from 50 to 80 °F
    sharpF = [np.array([50.0, np.nan, 60.0, 80.0, np.nan]), np.array([52.0, 53.0, np.nan, 70.0, np.nan])]
    blendF = [np.array([51.0, 52.0, 61.0, 79.0, np.nan]), np.array([53.0, 54.0, 66.0, 71.0, np.nan])]
    Dsyn = {"days": ["2026-12-13", "2026-12-14"], "sdays": ["2026-12-13", "2026-12-14"], "brkSharp": [[], []],
            "cube": [ns["T"](a) for a in blendF], "scube": [ns["T"](a) for a in sharpF],
            "cube16": [ns["T16"](a) for a in blendF], "scube16": [ns["T16"](a) for a in sharpF]}
    days = ns2["history_days"](Dsyn); hj = json.loads(json.dumps({"v": 1, "days": days}))   # (as the file would carry it)
    want = [np.array([50.0, 52.0, 60.0, 80.0, np.nan]), np.array([52.0, 53.0, 66.0, 70.0, np.nan])]
    def old_reader(day):   # the app before this branch: reads "t", knows only t8 (anything else would fall to chlorophyll), ignores unknown keys
        tag, b = day["t"].split(":", 1); v = np.frombuffer(base64.b64decode(b), "u1")
        return tag, np.where(v == 255, np.nan, 55 + 0.1 * v)
    def new_reader(day):   # this app: d.t16 || d.t
        s = day.get("t16") or day["t"]; tag, b = s.split(":", 1); v = np.frombuffer(base64.b64decode(b), "u1").astype(float)
        return tag, np.where(v == 255, np.nan, {"t8": 55 + 0.1 * v, "t16": 45 + 0.16 * v}[tag])
    olds, news = [old_reader(d) for d in hj["days"]], [new_reader(d) for d in hj["days"]]
    check("4 old reader: every history day's \"t\" is still t8", all(t_ == "t8" for t_, _ in olds), [t_ for t_, _ in olds])
    check("4 old reader: gets 55-80.4 °F, the values it always got (under 55 pinned to 55)",
          all(np.allclose(o, np.clip(w, 55, 80.4), atol=.051, equal_nan=True) for (_, o), w in zip(olds, want)), [list(np.round(o, 2)) for _, o in olds])
    check("4 old reader: exactly the old file's \"t\", \"clear\" and \"brk\" (the fill of the old T maps)",
          all(d["t"] == ns2["fill"](Dsyn["scube"][k], Dsyn["cube"][k])[0] and d["clear"] == ns2["fill"](Dsyn["scube"][k], Dsyn["cube"][k])[1] and d["brk"] == []
              for k, d in enumerate(hj["days"])))
    check("4 new reader: history days carry t16 under the new key \"t16\"", all(d.get("t16", "").startswith("t16:") for d in hj["days"]), [d.get("t16", "")[:4] for d in hj["days"]])
    check("4 new reader: gets the water under 55 °F (50, 52, 53) from t16",
          all(t_ == "t16" and np.allclose(n_, w, atol=.081, equal_nan=True) for (t_, n_), w in zip(news, want)), [list(np.round(n_, 2)) for _, n_ in news])
check("4 history.json keeps its old shape (v 1) for old apps", re.search(r'hist = \{"v": 1, ', mk) is not None)
if not MINI: check("4 app: the history slider prefers t16 and falls back to the old t8 map", re.search(r"unpack\(d\.t16 \|\| d\.t\)", app) is not None)
node = shutil.which("node")
if node and not MINI:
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
# review follow-up (LOW): the model's "now" averages as many hours as the radar's "now" did (1-3), and nowHours says how many it averaged
check("5 model_currents has now_hours()", hasattr(MC, "now_hours"))
if hasattr(MC, "now_hours"):
    rend = dt.datetime(2026, 12, 15, 6, tzinfo=dt.timezone.utc)
    check("5 model now: the radar's 1-hour now -> the model averages 1 hour", MC.now_hours({"nowHours": 1}, rend, rend) == 1)
    check("5 model now: the radar's 2-hour now -> 2", MC.now_hours({"nowHours": 2}, rend, rend) == 2)
    check("5 model now: an older radar file (no nowHours) -> 3", MC.now_hours({}, rend, rend) == 3)
    check("5 model now: no fresh radar, or the map at a later hour than the radar -> 3", MC.now_hours(None, None, rend) == 3 and MC.now_hours({"nowHours": 1}, rend, rend + MC.H) == 3)
mcs = src("model_currents.py")
check("5 model now: the nowHours stamp is the hours averaged, not a fixed 3", '"nowHours": 3' not in mcs and re.search(r'"nowHours": len\(now_files\)', mcs) is not None)
check("5 model now: the check uses the model over the radar's own hours, as many as the radar's now", re.search(r"sf = \[fname\(run, run_t, rend - k \* H\) for k in range\(nh\)\]", mcs) is not None)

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
check("6 day: 18 hours, 7 to 24 (spanning 17 hours, under 18: a tide phase never seen), isn't either", du[1] == -128, list(du[:5]))
check("6 day: 17 of 25 hours (2/3) spread through the day counts", du[2] != -128, list(du[:5]))
check("6 day: 16 of 25 hours, under 2/3, doesn't", du[3] == -128, list(du[:5]))
check("6 day: a cell with every hour counts", du[4] != -128, list(du[:5]))
# review follow-up (MEDIUM): the rule is per cell and tolerant of a gap. A radar outage over one quarter of the window (hours 7-12) no
# longer blanks the whole grid's drift ("24-hour average: —").
gap6 = [h for h in range(25) if not 7 <= h <= 12]
du = unpk(CU.grid("t", frame(list(range(25)), {0: gap6, 1: list(range(0, 17)), 2: list(range(0, 19))}))["du"])
check("6 day: a cell with a 6-hour gap mid-window (hours 7-12 missing, 19 hours spanning 24) counts", du[0] != -128, list(du[:5]))
check("6 day: a cell covered only in hours 0-16 (17 hours, spanning 16) doesn't", du[1] == -128, list(du[:5]))
check("6 day: a cell covered in hours 0-18 (19 hours, spanning 18) counts", du[2] != -128, list(du[:5]))
g = CU.grid("t", frame(gap6))
check("6 day: a radar outage over hours 7-12 for the whole grid keeps every cell's drift (cellsDay 16, not 0)", g["cellsDay"] == 16, (g["cellsDay"], g["dayHours"]))
g = CU.grid("t", frame(gap6, drop_rows=range(7, 13)))
check("6 day: ... and the same when those hours are missing from the data altogether", g["cellsDay"] == 16, (g["cellsDay"], g["dayHours"]))
# review (Dec 15, 2026): a day's drift needs an absolute minimum of coverage, not just a share of what little there is: at least 12 covered
# hours spanning at least 18 hours, and at least 4 cells. Short of that every cell is published missing (-128), as for any cell without data.
for nm, hc, ch in (("one hour", [24], None), ("10 hours in a row", list(range(10)), None), ("13 hours spanning 12", list(range(13)), None),
                   ("11 hours spread over the whole day", list(range(0, 22, 2)), None), ("3 cells only, all day", list(range(25)), {c: [] for c in range(3, 16)})):
    g = CU.grid("t", frame(hc, ch))
    check(f"6 day: {nm} is too little coverage for a day's drift: every cell missing (cellsDay 0, du/dv all -128)",
          g["cellsDay"] == 0 and (unpk(g["du"]) == -128).all() and (unpk(g["dv"]) == -128).all(), (g["cellsDay"], g["dayHours"]))
g = CU.grid("t", frame(list(range(0, 24, 2))))
check("6 day: 12 covered hours spanning 22 hours is enough (cellsDay 16)", g["cellsDay"] == 16, (g["cellsDay"], g["dayHours"]))
g = CU.grid("t", frame([24]))
check("6 day: the 'now' reading is unaffected by a missing day (one hour, 16 cells)", g["cellsNow"] == 16 and g["nowHours"] == 1, (g["cellsNow"], g["nowHours"]))

# ---------- 6 (app). how many hours "now" is, in the app's words ----------
cw = None if MINI else re.search(r"^const curHoursTxt = .*$", app, re.M)
if not MINI: check("6 app: has curHoursTxt() for the radar's now window", cw is not None)
if cw and node:
    js = ("const curGrid = c => c && c.g;\n" + cw.group(0) + "\nconsole.log(JSON.stringify([1, 2, 3, undefined, 0, 7].map(h => { const c = { g: h === undefined ? {} : { nowHours: h } };"
          " return [curHoursTxt(c), curHoursTxt(c, true)]; }).concat([[curHoursTxt(null), curHoursTxt(null, true)]])))")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f: f.write(js)
    try: r = json.loads(subprocess.run([node, f.name], capture_output=True, text=True, timeout=60).stdout)
    except Exception as e: r = []; print(e)  # noqa: BLE001
    finally: os.unlink(f.name)
    check("6 app: nowHours 1/2/3 -> 'last hour' / 'last 2 hours' / 'last 3 hours' (short: last hour / last 2 h / last 3 h)",
          r[:3] == [["last hour", "last hour"], ["last 2 hours", "last 2 h"], ["last 3 hours", "last 3 h"]], r)
    check("6 app: no nowHours (an older currents.json), or a value out of range -> 'last 3 hours', as before", all(x == ["last 3 hours", "last 3 h"] for x in r[3:]), r[3:])
if not MINI: check("6 app: the harbor current line and the tap readout use curHoursTxt, not a fixed 'last 3 hours'",
      "last 3 hours, to ${" not in app and "HF radar, last 3 h to" not in app and "${esc(curHoursTxt(c0))}, to ${" in app and "HF radar, ${esc(curHoursTxt(n0, true))} to" in app)

# ---------- 9. b_text: the words match the statistic ----------
bt = src("b_text.py")
bad = [m_.group(0) for m_ in re.finditer(r"\{[^{}]*(?:\['rms'\]|\['loo'\]|\['looBy'\]|\[\"looBy\"\]|rep\['looBy'\])[^{}]*\}[^{}\n]{0,40}typical", bt)]
check("9 b_text: no root-mean-square number is called 'typical'", not bad, bad)
check("9 b_text: says what the number is, in plain words", "root-mean-square" in bt)
app = (ROOT / "web" / "app.js").read_text(encoding="utf-8") if isinstance(ROOT, Path) else open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
check("9 app: the Accuracy check line never calls the hidden-buoy root-mean-square a typical miss", not re.search(r"st\.loo\.toFixed\(2\)\}°F typical", app) and "root-mean-square miss" in app)

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
