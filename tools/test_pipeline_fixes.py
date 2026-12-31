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
 10 currents.py / forecast_currents.py / model_currents.py: a radar hour never goes back past a valid newer one already live
    or kept (plans/radar-hour-regress.md)
 11 forecast_currents.py: every radar hour under its own time (NDBC's reply checked against the indexes asked for), an hour
    a source left out at the end asked once of the other source; a grid's axes nonempty, finite, 1-D and the record's, cached or
    incoming; NDBC's reply times its axes' own seconds (plans/radar-axis-check.md)
(8, wind.py's fog and thunder reach, is in tools/test_wind_waves.py.)      usage: python3 tools/test_pipeline_fixes.py"""
import time, base64, datetime as dt, json, os, re, shutil, subprocess, sys, tempfile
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
if not MINI:
    # Test the label the app actually displays. Old files without metadata must not invent a three-hour window.
    functions = [re.search(r"^function " + name + r"\(.*\) \{[\s\S]*?^\}", app, re.M)
                 for name in ('radarTime', 'gridIssue', 'sampleLabel', 'observationLabel')]
    check("6 app: the harbor and point both use the same radar observation label",
          all(functions) and "esc(observationLabel(c0))" in app and "bajaCurNote() : observationLabel(n)" in app)
    if all(functions) and node:
        js = """
const CUR_OLD_H = 6, C = {}, radarStamp = {format: () => '09:00 PT'}, curGrid = c => c.grid;
const end = Date.parse('2026-12-11T17:00Z');
Date.now = () => end + 3600000;
""" + '\n'.join(m.group(0) for m in functions) + """
console.log(JSON.stringify([1, 2, 3, undefined, 0, 4].map(h => {
  const grid = {end, hasNow:true, nowHours:h};
  return observationLabel({g:'2 km', grid, support:1});
})));
"""
        r = json.loads(subprocess.run([node, '-e', js], check=True, capture_output=True, text=True, timeout=30).stdout)
        check("6 app: each valid grid shows its hours, support and end time",
              r[:3] == [f"2 km radar · direct · 100% grid support · {h} h grid through 09:00 PT" for h in (1, 2, 3)], r)
        check("6 app: unknown hours are omitted, invalid windows are marked unverified",
              r[3:] == ["2 km radar · direct · 100% grid support · grid through 09:00 PT",
                        "2 km radar · window unverified", "2 km radar · window unverified"], r)

# ---------- 9. b_text: the words match the statistic ----------
bt = src("b_text.py")
bad = [m_.group(0) for m_ in re.finditer(r"\{[^{}]*(?:\['rms'\]|\['loo'\]|\['looBy'\]|\[\"looBy\"\]|rep\['looBy'\])[^{}]*\}[^{}\n]{0,40}typical", bt)]
check("9 b_text: no root-mean-square number is called 'typical'", not bad, bad)
check("9 b_text: says what the number is, in plain words", "root-mean-square" in bt)
app = (ROOT / "web" / "app.js").read_text(encoding="utf-8") if isinstance(ROOT, Path) else open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8").read()
check("9 app: the hidden-buoy root-mean-square is never called a typical miss, and no longer shown (Kyle, Dec 15)", not re.search(r"st\.loo\.toFixed\(2\)\}°F typical", app) and "root-mean-square" not in app)

# ---------- 10. radar hours never go back (plans/radar-hour-regress.md, Dec 16, 2026) ----------
# Reviewer repros: Dec 15 23:35 -> Dec 16 00:41 UTC currents.json 6 km nowEnd 22Z -> 20Z and curfc.json t0h with it; Dec 16 02:48 -> 03:42
# both grids back an hour or more (2 km 01Z -> 00Z, 6 km -> 23Z) with live_copy never asked; the model followed 6 km back.
# currents.json (10a-10g) and curfc.json (10h-10m) are checked on their own: neither block reads the other's output.
import forecast_currents as FC
NOWH = pd.Timestamp.now(tz="UTC").floor("h")
st = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
def rframe(end, blank_last=0, cells=16):
    """25 hourly maps on a 4x4 grid ending at `end`; the last blank_last hours present but empty (withdrawn by QC); `cells` cells
    carry the newest hour (fewer = thinner coverage)."""
    rows = []
    for h in range(25):
        t = end - pd.Timedelta(hours=24 - h); off = h >= 25 - blank_last
        for c in range(16):
            on = not off and (h < 24 or c < cells)
            rows.append((t.strftime("%Y-%m-%dT%H:%M:%SZ"), 32.0 + .05 * (c // 4), -119.0 + .05 * (c % 4), .1 if on else np.nan, .0 if on else np.nan))
    return pd.DataFrame(rows, columns=["time", "latitude", "longitude", "water_u", "water_v"])
def live_grid(name, end):
    return {**radar_grid(name, st(end), -.2, .2), "nowStart": st(end - pd.Timedelta(hours=2)), "nowHours": 3, "cellsNow": 9, "src": "live", "live": True}
def run_currents(fresh, live):
    """currents.main with fake downloads ({name: frame or None for a failed download}) and a fake live site; (currents.json, live_copy calls)."""
    calls = []; tmp = tempfile.mkdtemp(); saved = (CU.download, CU.live_copy, CU.OUT)
    names = {ds: name for name, ds, *_ in CU.GRIDS}
    def dl(ds, nds, hours, la, lo):
        f = fresh[names[ds]]
        if f is None: raise RuntimeError(f"{ds}: down")
        return f, "dods.ndbc.noaa.gov"
    def lc(): calls.append(1); return {"grids": [live_grid(n, e) for n, e in live.items()]}
    CU.download, CU.live_copy, CU.OUT = dl, lc, os.path.join(tmp, "data", "currents.json")
    try: CU.main(); out = json.load(open(CU.OUT))
    finally: CU.download, CU.live_copy, CU.OUT = saved; shutil.rmtree(tmp, ignore_errors=True)
    return {g["name"]: g for g in out["grids"]}, len(calls), out
hr = lambda k: NOWH - pd.Timedelta(hours=k)
# 10a: the 00:41 build: 2 km the same hour as live, 6 km two hours older than live
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(3))}, {"2 km": hr(1), "6 km": hr(1)})
check("10a live_copy is asked when a download succeeds (it was never asked on main)", nc == 1, nc)
check("10a 6 km: the newer live hour stays published, with its own times", g["6 km"]["nowEnd"] == st(hr(1)) and g["6 km"].get("live") is True, g["6 km"].get("nowEnd"))
check("10a 6 km: the fallback is flagged (reused, keptNewer, freshEnd = the older hour downloaded)",
      g["6 km"].get("reused") is True and g["6 km"].get("keptNewer") is True and g["6 km"].get("freshEnd") == st(hr(3)), {k: g["6 km"].get(k) for k in ("reused", "keptNewer", "freshEnd")})
check("10a 2 km: same hour as live -> the fresh grid (equal-hour repair), unflagged", g["2 km"]["nowEnd"] == st(hr(1)) and "live" not in g["2 km"] and not g["2 km"].get("reused") and not g["2 km"].get("keptNewer"), g["2 km"].get("nowEnd"))
# 10b: the 03:42 build: both grids back
g, nc, out = run_currents({"2 km": rframe(hr(2)), "6 km": rframe(hr(4))}, {"2 km": hr(1), "6 km": hr(2)})
check("10b both regressed: live_copy asked once, both newer live hours kept", nc == 1 and g["2 km"]["nowEnd"] == st(hr(1)) and g["6 km"]["nowEnd"] == st(hr(2)), (nc, g["2 km"]["nowEnd"], g["6 km"]["nowEnd"]))
check("10b both regressed: both flagged, each with its own older fresh hour", g["2 km"].get("keptNewer") and g["2 km"].get("freshEnd") == st(hr(2)) and g["6 km"].get("keptNewer") and g["6 km"].get("freshEnd") == st(hr(4)))
check("10b both kept: the source line doesn't claim a download that wasn't published", "NDBC" not in out["source"], out["source"])
# 10c: one grid regressing leaves the other alone, both ways
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(4))}, {"2 km": hr(3), "6 km": hr(2)})
check("10c only 6 km regressed: 2 km's newer fresh grid is published, unflagged", g["2 km"]["nowEnd"] == st(hr(1)) and "live" not in g["2 km"] and not g["2 km"].get("keptNewer"))
check("10c only 6 km regressed: 6 km kept", g["6 km"]["nowEnd"] == st(hr(2)) and g["6 km"].get("keptNewer") is True)
g, nc, out = run_currents({"2 km": rframe(hr(4)), "6 km": rframe(hr(1))}, {"2 km": hr(2), "6 km": hr(3)})
check("10c only 2 km regressed: 6 km's newer fresh grid is published, unflagged", g["6 km"]["nowEnd"] == st(hr(1)) and "live" not in g["6 km"] and not g["6 km"].get("keptNewer"))
check("10c only 2 km regressed: 2 km kept", g["2 km"]["nowEnd"] == st(hr(2)) and g["2 km"].get("keptNewer") is True)
# 10d: equal hour, better coverage: the fresh grid
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(2), cells=16)}, {"2 km": hr(1), "6 km": hr(2)})
check("10d equal hour: the fresh grid's coverage repair is published", "live" not in g["6 km"] and g["6 km"]["cellsNow"] == 16 and not g["6 km"].get("reused"), (g["6 km"].get("live"), g["6 km"].get("cellsNow")))
# 10e: withdrawal: the source reaches the live hour but QC emptied it (and the one before): the live grid is not kept
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(1), blank_last=2)}, {"2 km": hr(1), "6 km": hr(1)})
check("10e withdrawn: the source sends the live hour empty -> the fresh (older) grid, not the withdrawn live one",
      "live" not in g["6 km"] and g["6 km"]["nowEnd"] == st(hr(3)) and not g["6 km"].get("keptNewer"), (g["6 km"].get("live"), g["6 km"]["nowEnd"]))
# 10f: expiry: a newer live grid past 12 hours old, or dated in the future, is not kept
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(16))}, {"2 km": hr(1), "6 km": hr(14)})
check("10f expired: a newer live grid 14 hours old isn't kept over the fresh one", "live" not in g["6 km"] and g["6 km"]["nowEnd"] == st(hr(16)), g["6 km"].get("nowEnd"))
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(1))}, {"2 km": hr(1), "6 km": NOWH + pd.Timedelta(hours=3)})
check("10f a live grid dated in the future isn't kept", "live" not in g["6 km"] and g["6 km"]["nowEnd"] == st(hr(1)), g["6 km"].get("nowEnd"))
# a failed download still keeps the live grid as before (reused, not keptNewer)
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": None}, {"2 km": hr(1), "6 km": hr(5)})
check("10f a failed download still keeps the live grid (reused, no keptNewer)", g["6 km"].get("live") and g["6 km"].get("reused") is True and not g["6 km"].get("keptNewer"))
# 10g: the model aligns to the 6 km hour currents.json publishes after the check (the kept hour, not the regressed one)
check("10g model_currents has radar_hour()", hasattr(MC, "radar_hour"))
if hasattr(MC, "radar_hour"):
    now = NOWH.to_pydatetime() + dt.timedelta(minutes=40)
    g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": rframe(hr(3))}, {"2 km": hr(1), "6 km": hr(1)})
    radar = [x for x in out["grids"] if not x.get("model")]
    g6, rend, end = MC.radar_hour(radar, now)
    check("10g model after the check: rend and end are the kept 6 km hour, not the regressed download", rend == hr(1).to_pydatetime() and end == rend, (rend, end))
    q = MC.qc([x for x in radar if x["name"] == "6 km"], rend, *F(-.2, .2), *F(-.2, .2))   # (the kept 6 km grid alone: the fresh 2 km test grid runs another way)
    check("10g a kept-newer grid is the radar's newest picture: the model's 'now' is scored against it", q["modelNow"] == 1.0 and q["nNow"] > 30, q)
    g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": None}, {"2 km": hr(1), "6 km": hr(2)})
    g6, rend, end = MC.radar_hour([x for x in out["grids"] if not x.get("model")], now)
    check("10g a plain reused grid (download failed) still doesn't set the model's hour", rend is None and end == NOWH.to_pydatetime(), (rend, end))
md = src("model_depth.py")
check("10g model_depth aligns the same way (model_currents.radar_hour)", "radar_hour(" in md and 'not g.get("reused")), None)' not in md)

# 10h-10m: curfc.json's kept 48-day record (forecast_currents.record) with a fake source
LA2, LO2 = (32.40, 33.62), (-118.70, -117.05); FLAT, FLON = np.array([32.40, 33.0, 33.62]), np.array([-118.70, -117.9, -117.05]); TT = FC.KEEP_DAYS * 24 + 1
def run_record(cache_end, src_end, now_h, src_val=60.0, empty=(), ds="ucsdHfrW6"):
    """record() with a saved record ending at cache_end (cell values = hour % 50) and a CoastWatch copy whose newest hour is src_end
    (its hours all src_val; hours in `empty` sent with no data). Returns (h0, U, the saved file's h0 and length, fetch calls)."""
    tmp = tempfile.mkdtemp(); calls = []; saved = (FC.IN, FC.newest_hour, FC.fetch, list(FC.SKIP), list(FC.SERVERS))
    h0c = cache_end - TT + 1; u = ((h0c + np.arange(TT)) % 50).astype("int8")[:, None].repeat(9, 1)
    np.savez_compressed(os.path.join(tmp, f"hfr_{ds}.npz"), h0=h0c, lat=FLAT, lon=FLON, u=u, v=u)
    def fk(ds_, la, lo, a, b):
        calls.append((a, b)); hrs = np.arange(a, b + 1)
        x = np.full((len(hrs), 3, 3), src_val, "float32"); x[np.isin(hrs, list(empty))] = np.nan
        return hrs, FLAT, FLON, x, x.copy()
    FC.IN, FC.newest_hour, FC.fetch = tmp, (lambda d: src_end), fk
    FC.SKIP.append("dods.ndbc.noaa.gov"); FC.SERVERS[:] = FC.SERVERS or ["https://coastwatch.pfeg.noaa.gov/erddap"]
    try:
        h0, lat, lon, U, V = FC.record(ds, LA2, LO2, now_h); z = np.load(os.path.join(tmp, f"hfr_{ds}.npz")); sv = (int(z["h0"]), len(z["u"]))
    finally:
        FC.IN, FC.newest_hour, FC.fetch = saved[0], saved[1], saved[2]; FC.SKIP[:] = saved[3]; FC.SERVERS[:] = saved[4]; shutil.rmtree(tmp, ignore_errors=True)
    return h0, U, sv, calls
at = lambda h0, U, h: U[h - h0] if 0 <= h - h0 < len(U) else np.full(U.shape[1], np.nan)
t0h = lambda h0, U: int(h0 + FC.start_hour(U))   # as forecast_currents.main stamps a grid's t0h
h0, U, sv, calls = run_record(499270, 499268, 499271)
check("10h the record isn't cut back: kept to 499270 when the source says 499268", h0 + len(U) - 1 == 499270, h0 + len(U) - 1)
check("10h ...and saved that way", sv[0] + sv[1] - 1 == 499270, sv)
check("10h the newer kept hours keep their own values", at(h0, U, 499270)[0] == 499270 % 50 and at(h0, U, 499269)[0] == 499269 % 50, (at(h0, U, 499269)[0], at(h0, U, 499270)[0]))
check("10h curfc t0h stays at the kept hour (499270), not the source's 499268", t0h(h0, U) == 499270, t0h(h0, U))
check("10i the source's own newest hours are read again (late fills)", at(h0, U, 499268)[0] == 60 and at(h0, U, 499264)[0] == 60, (at(h0, U, 499264)[0], at(h0, U, 499268)[0]))
h0, U, sv, calls = run_record(499270, 499268, 499271, empty=(499267,))
check("10j withdrawal: an hour the source now sends empty is emptied", np.isnan(at(h0, U, 499267)).all() and at(h0, U, 499270)[0] == 499270 % 50)
h0, U, sv, calls = run_record(499270, 499270, 499271)
check("10k equal hour: the source's copy of 499270 replaces the kept one (repair)", h0 + len(U) - 1 == 499270 and at(h0, U, 499270)[0] == 60, at(h0, U, 499270)[0])
h0, U, sv, calls = run_record(499290, 499270, 499271)
check("10l a kept record ending in the future (past now + 2 h) isn't kept past the source", h0 + len(U) - 1 == 499270, h0 + len(U) - 1)
h0, U, sv, calls = run_record(499270, 499272, 499273, ds="ucsdHfrW2")
check("10m 2 km with a fresher source: extended as before", h0 + len(U) - 1 == 499272 and at(h0, U, 499272)[0] == 60, h0 + len(U) - 1)
# 10n: the record says which hours a reply held this run, and when (past_currents.freshen trusts only those; plans/radar-late-reading.md)
def marks(cache_end, src_end, fail=False, gap=None):
    tmp = tempfile.mkdtemp(); saved = (FC.IN, FC.newest_hour, FC.fetch, list(FC.SKIP), list(FC.SERVERS)); h0c = cache_end - TT + 1; u = np.full((TT, 9), 7, "int8")
    np.savez_compressed(os.path.join(tmp, "hfr_ucsdHfrW6.npz"), h0=h0c, lat=FLAT, lon=FLON, u=u, v=u, got=[1, 2], at=3)   # (an earlier run's marks)
    def fk(ds_, la, lo, a, b):
        if fail: raise RuntimeError("no answer")
        hrs = np.arange(a, b + 1); x = np.full((len(hrs), 3, 3), 9, "float32"); x[-1] = np.nan; k = hrs != gap; return hrs[k], FLAT, FLON, x[k], x[k].copy()   # (its newest hour sent empty: held, and blank)
    FC.IN, FC.newest_hour, FC.fetch = tmp, (lambda d: src_end), fk; FC.SKIP.append("dods.ndbc.noaa.gov"); FC.SERVERS[:] = FC.SERVERS or ["https://coastwatch.pfeg.noaa.gov/erddap"]
    try:
        FC.record("ucsdHfrW6", LA2, LO2, cache_end + 3); z = np.load(os.path.join(tmp, "hfr_ucsdHfrW6.npz")); return ([int(x) for x in z["got"]], float(z["at"])) if "got" in z else None
    finally:
        FC.IN, FC.newest_hour, FC.fetch = saved[0], saved[1], saved[2]; FC.SKIP[:] = saved[3]; FC.SERVERS[:] = saved[4]; shutil.rmtree(tmp, ignore_errors=True)
t_was = time.time(); m = marks(499270, 499272)
check("10n the saved record says which hours were read, and when", bool(m) and m[0] == list(range(499265, 499273)) and t_was - 1 <= m[1] <= time.time() + 1, m)
m = marks(499270, 499268); check("10n a source behind the record: only up to the hour it held", bool(m) and m[0][-1] == 499268, m)
m = marks(499270, 499272, gap=499268); check("10n an hour the reply leaves out isn't claimed", bool(m) and m[0] == [h for h in range(499265, 499273) if h != 499268], m)
check("10n nobody answered: the saved record claims no reading, not even the run's before", marks(499270, 499272, fail=True) is None)

# 10n-10p: review HOLD on 09256d88 (Dec 16, 2026)
# 10n: a kept 1-hour 2 km window and a fresh 3-hour 6 km window both end at the same hour. The model's "now" (su) is the 6 km window's
# 3-hour field; the 2 km's 1-hour window turned the other way (a synthetic turn: it matched the model's own 1-hour field, not passed
# here). Scoring both against the 3-hour field gave 25% "now" against 75% daily and swapped the map to the daily mean.
def win_grid(name, nowEnd, hours, ru, rv, n_side, **flags):
    lat0, lon0, d = 32.3, -119.6, 0.3 / n_side
    end = pd.Timestamp(nowEnd)
    return {"name": name, "lat0": lat0, "lon0": lon0, "dlat": d, "dlon": d, "ny": n_side, "nx": n_side, "nowEnd": nowEnd, "nowHours": hours,
            "nowStart": st(end - pd.Timedelta(hours=hours - 1)), "nu": pack(np.full(n_side * n_side, ru)), "nv": pack(np.full(n_side * n_side, rv)),
            "du": pack(np.full(n_side * n_side, ru)), "dv": pack(np.full(n_side * n_side, rv)), **flags}
w10 = "2026-12-16T10:00Z"; rend10 = dt.datetime(2026, 12, 16, 10, tzinfo=dt.timezone.utc)
both = [win_grid("2 km", w10, 1, .2, -.2, 12, reused=True, keptNewer=True, freshEnd="2026-12-16T09:00Z"),   # 144 cells, 1 hour, runs down the coast
        win_grid("6 km", w10, 3, -.2, .2, 7)]                                                                # 49 cells, 3 hours, up the coast
q = MC.qc(both, rend10, *F(-.2, .2), *F(.2, -.2))   # su = the 6 km window's 3-hour field (up), the 24-hour mean down
check("10n both grids together: 'now' is scored only against the window the model's field was made for (the 6 km's 3 hours)",
      q["modelNow"] == 1.0 and q["nNow"] == 49, {k: q[k] for k in ("modelNow", "nNow", "dayVsNow")})
check("10n ...so a 1-hour 2 km window can't swap the map to the daily mean", q["dayNow"] is False, q)
check("10n the 2 km window is still scored for the 24-hour drift", q["nDay"] == 144 + 49, q["nDay"])
q = MC.qc([win_grid("2 km", w10, 3, -.2, .2, 12, reused=True, keptNewer=True), win_grid("6 km", w10, 3, -.2, .2, 7)], rend10, *F(-.2, .2), *F(.2, -.2))
check("10n the same 3-hour window on both grids: both scored", q["modelNow"] == 1.0 and q["nNow"] == 144 + 49, {k: q[k] for k in ("modelNow", "nNow")})
q = MC.qc([win_grid("2 km", w10, 3, -.2, .2, 12, nowStart="2026-12-16T07:00Z"), win_grid("6 km", w10, 3, -.2, .2, 7)], rend10, *F(-.2, .2), *F(.2, -.2))
check("10n same end and hours but another start (a gap): not the same window, not scored", q["nNow"] == 49, q["nNow"])

# 10o: the live hour (hr 2) absent from the download, a later hour present but blank: not a withdrawal (the live hour was never
# re-sent empty), so the live grid stays. Only the live hour itself present and empty withdraws it (10e).
def hframe(end, status):
    """25 hourly maps on a 4x4 grid ending at `end`; status {hours back from end: 'gone' (no rows) or 'blank' (rows, no data)}."""
    rows = []
    for h in range(25):
        back = 24 - h; t = end - pd.Timedelta(hours=back); s = status.get(back)
        if s == "gone": continue
        for c in range(16):
            rows.append((t.strftime("%Y-%m-%dT%H:%M:%SZ"), 32.0 + .05 * (c // 4), -119.0 + .05 * (c % 4), np.nan if s == "blank" else .1, np.nan if s == "blank" else .0))
    return pd.DataFrame(rows, columns=["time", "latitude", "longitude", "water_u", "water_v"])
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": hframe(hr(1), {1: "gone", 0: "blank"})}, {"2 km": hr(1), "6 km": hr(2)})
check("10o live hour absent, a later hour blank: the live grid stays (not taken for a withdrawal)",
      g["6 km"].get("live") is True and g["6 km"]["nowEnd"] == st(hr(2)) and g["6 km"].get("keptNewer") is True and g["6 km"].get("freshEnd") == st(hr(3)),
      (g["6 km"].get("live"), g["6 km"]["nowEnd"], g["6 km"].get("freshEnd")))
g, nc, out = run_currents({"2 km": rframe(hr(1)), "6 km": hframe(hr(1), {1: "blank", 0: "gone"})}, {"2 km": hr(1), "6 km": hr(2)})
check("10o the live hour itself re-sent empty (the hour after it absent): withdrawn, the fresh grid stands",
      "live" not in g["6 km"] and g["6 km"]["nowEnd"] == st(hr(3)) and not g["6 km"].get("keptNewer"), (g["6 km"].get("live"), g["6 km"]["nowEnd"]))

# 10p: depth follows the surface model's published hour. The radar ends 09Z; the surface step ran at 14:59:59 (09Z is within 6 hours,
# so its "now" ends 09Z), the depth step at 15:00:01 (past 6 hours, it would take 15Z on its own).
import model_depth as MD
r9 = [win_grid("6 km", "2026-12-16T09:00Z", 3, -.2, .2, 7)]
t_surf, t_depth = dt.datetime(2026, 12, 16, 14, 59, 59, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 16, 15, 0, 1, tzinfo=dt.timezone.utc)
h9 = dt.datetime(2026, 12, 16, 9, tzinfo=dt.timezone.utc)
check("10p the surface step at 14:59:59 ends at the radar's 09Z", MC.radar_hour(r9, t_surf)[2] == h9, MC.radar_hour(r9, t_surf)[2])
check("10p model_depth has depth_hour()", hasattr(MD, "depth_hour"))
if hasattr(MD, "depth_hour"):
    surf = {"name": "model", "model": True, "nowEnd": "2026-12-16T09:00Z"}
    check("10p depth at 15:00:01 uses the surface's published 09Z, not 15Z", MD.depth_hour(r9 + [surf], t_depth) == h9, MD.depth_hour(r9 + [surf], t_depth))
    check("10p no surface grid this run: depth falls back to the radar rule", MD.depth_hour(r9, t_depth) == dt.datetime(2026, 12, 16, 15, tzinfo=dt.timezone.utc), MD.depth_hour(r9, t_depth))

# ---------- 11. forecast_currents.record(): every radar hour under its own time (plans/radar-axis-check.md) ----------
# Fake CoastWatch (both ERDDAP servers) and NDBC THREDDS at the HTTP level, under polite's own count: get(), fetch(), fetch_ndbc(),
# dods() and the netCDF reader run for real. NDBC's u for hour h is nd(h) cm/s (v = -u), CoastWatch's 20 (v -10), the kept
# record's h % 10 (v the same, negative).
import contextlib, io, math, struct, urllib.error
from collections import Counter
from urllib.parse import unquote
from scipy.io import netcdf_file
import polite
E = 499271; NOW = E + 1; H = 3600
nd = lambda h: (h * 7) % 45 + 50                          # different every hour for 45 hours: a reading under another hour shows
NLAT = np.array([32.0, 32.40, 33.0, 33.62, 34.1], "float32"); NLON = np.array([-119.2, -118.70, -117.9, -117.05, -116.5], "float32")   # NDBC's whole grid, ours inside
CWS = ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]
PF, UP, ND = "coastwatch.pfeg.noaa.gov", "upwell.pfeg.noaa.gov", "dods.ndbc.noaa.gov"
class Resp(io.BytesIO):
    def __enter__(s): return s
    def __exit__(s, *a): return False
def enc(arrs):
    """A DAP2 .dods reply: [(type, name, [(dim, n)], values)] in order (16-bit numbers travel as 32, as dods() reads them)."""
    head = "Dataset {\n" + "".join(f"    {t} {n}" + "".join(f"[{d} = {k}]" for d, k in dims) + ";\n" for t, n, dims, _ in arrs) + "} fake;\nData:\n"
    code = {"Int16": ">i4", "Int32": ">i4", "Float32": ">f4"}
    return head.encode() + b"".join(struct.pack(">II", np.size(v), np.size(v)) + np.asarray(v).astype(code[t]).tobytes() for t, _, _, v in arrs)
class Radar:
    """cw: the newest hour CoastWatch lists (None: down); cw_end: the newest it really sends (a 200 short of its listing); blank /
    thin: hours it sends with no data / one cell of 9; cw_data_down: its data requests refused. nd_end: NDBC's newest hour (None:
    down); roll: its window moves that many hours on after the axes are read; v_off: its v's time map that many hours off u's;
    reply_lat: its reply's lat lines a cell off its own axes; grid_lat: its whole grid a cell off ours (axes and replies agree);
    nd_data_down: its data requests refused. cw_lat: the latitude CoastWatch's replies list (None: the record's own); t_off_s:
    seconds added to both of NDBC's reply time maps (u's and v's alike)."""
    def __init__(s, cw=None, cw_end=None, blank=(), thin=(), cw_data_down=False, nd_end=None, roll=0, v_off=0, reply_lat=False, grid_lat=False, nd_data_down=False, cw_lat=None, t_off_s=0):
        s.cw, s.cw_end, s.blank, s.thin, s.cw_data_down = cw, cw if cw_end is None else cw_end, set(blank), set(thin), cw_data_down
        s.nd_end, s.roll, s.v_off, s.reply_lat, s.nd_data_down = nd_end, roll, v_off, reply_lat, nd_data_down
        s.cw_lat, s.t_off_s = cw_lat, t_off_s
        s.hours = list(range(nd_end - TT - 30, nd_end + 1)) if nd_end is not None else []; s.lat = NLAT + np.float32(0.054 if grid_lat else 0)
        s.cw_data, s.nd_data = [], []
    def open(s, req, data=None, timeout=None, *a, **k):
        u = unquote(req.full_url); host = u.split("/")[2]
        def no(code=503): raise urllib.error.HTTPError(u, code, "refused (test)", {}, None)
        if host in (PF, UP):
            if s.cw is None: no()
            if "time[(last)]" in u: return Resp(f"time\nUTC\n{dt.datetime.fromtimestamp(s.cw * H, dt.timezone.utc):%Y-%m-%dT%H:00:00Z}\n".encode())
            a, b = (int(dt.datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp()) // H for x in re.search(r"water_u\[\((.*?)\):1:\((.*?)\)\]", u).groups())
            s.cw_data.append((a, b))
            if s.cw_data_down: no()
            hrs = np.arange(a, min(b, s.cw_end) + 1)
            if not len(hrs): no(404)   # (ERDDAP: no matching results)
            bio = io.BytesIO(); f = netcdf_file(bio, "w")
            for n, x in (("time", hrs * float(H)), ("latitude", FLAT if s.cw_lat is None else s.cw_lat), ("longitude", FLON)):
                f.createDimension(n, len(x)); f.createVariable(n, "d", (n,))[:] = x
            for n, val in (("water_u", .2), ("water_v", -.1)):
                x = np.full((len(hrs), 9), val, "float32")
                for i, h in enumerate(hrs):
                    if h in s.blank: x[i] = -999
                    elif h in s.thin: x[i, 1:] = -999
                w = f.createVariable(n, "f", ("time", "latitude", "longitude")); w._FillValue = np.float32(-999); w[:] = x.reshape(len(hrs), 3, 3)
            f.flush(); return Resp(bio.getvalue())
        if host == ND:
            if s.nd_end is None: no()
            if u.endswith(".das"): return Resp(b"Attributes {\n    u {\n        Float32 scale_factor 0.01;\n        Int16 _FillValue -32768;\n    }\n}\n")
            if u.endswith("?lat,lon,time"):
                out = enc([("Float32", "lat", [("lat", len(s.lat))], s.lat), ("Float32", "lon", [("lon", len(NLON))], NLON), ("Int32", "time", [("time", len(s.hours))], np.array(s.hours) * H)])
                if s.roll: s.hours = s.hours[s.roll:] + [s.hours[-1] + 1 + k for k in range(s.roll)]
                return Resp(out)
            t0, t1, j0, j1, i0, i1 = map(int, re.search(r"\?u\[(\d+):1:(\d+)\]\[(\d+):1:(\d+)\]\[(\d+):1:(\d+)\]", u).groups())
            hrs = np.array(s.hours[t0:t1 + 1]); s.nd_data.append((int(hrs[0]), int(hrs[-1])))
            if s.nd_data_down: no()
            n, ny, nx = len(hrs), j1 - j0 + 1, i1 - i0 + 1; la = s.lat[j0:j1 + 1] + np.float32(0.054 if s.reply_lat else 0); lo = NLON[i0:i1 + 1]
            val = np.array([nd(h) for h in hrs])[:, None, None] * np.ones((1, ny, nx), "int64")
            grid = lambda nm, x, tm: [("Int16", nm, [("time", n), ("lat", ny), ("lon", nx)], x), ("Int32", "time", [("time", n)], tm),
                                      ("Float32", "lat", [("lat", ny)], la), ("Float32", "lon", [("lon", nx)], lo)]
            return Resp(enc(grid("u", val, hrs * H + s.t_off_s) + grid("v", -val, (hrs + s.v_off) * H + s.t_off_s)))
        raise AssertionError(u)
def radar_run(fake, cache_end=None, cache_blank=(), ds="ucsdHfrW6", cache_lat=None, cache_cells=9):
    """record() with a kept record ending at cache_end (None: a cold start), hours in cache_blank kept empty (an earlier
    withdrawal), and the fake servers. cache_lat: the kept record's latitude (None: the record's own); cache_cells: cells per kept
    hour. Returns (h0, U, V, requests per host from polite's own log, the error raised or None)."""
    tmp = tempfile.mkdtemp(); saved = (FC.IN, list(FC.SKIP), list(FC.SERVERS), polite._orig_urlopen, polite.LOG, FC.time.sleep)
    if cache_end is not None:
        hc = cache_end - TT + 1 + np.arange(TT); u = (hc % 10).astype("int8")[:, None].repeat(cache_cells, 1); u[np.isin(hc, list(cache_blank))] = -128
        np.savez_compressed(os.path.join(tmp, f"hfr_{ds}.npz"), h0=hc[0], lat=FLAT if cache_lat is None else cache_lat, lon=FLON, u=u, v=np.where(u == -128, -128, -u).astype("int8"))
    FC.IN = tmp; FC.SKIP[:] = []; FC.SERVERS[:] = CWS; polite._orig_urlopen = fake.open; polite.LOG = os.path.join(tmp, "req.log"); FC.time.sleep = lambda x: None
    h0 = U = V = err = None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            try: h0, lat, lon, U, V = FC.record(ds, LA2, LO2, NOW)
            except RuntimeError as e: err = e
        n = Counter(r[0] for r in polite.read_log())
    finally:
        FC.IN, polite._orig_urlopen, polite.LOG, FC.time.sleep = saved[0], saved[3], saved[4], saved[5]; FC.SKIP[:] = saved[1]; FC.SERVERS[:] = saved[2]
        shutil.rmtree(tmp, ignore_errors=True)
    return h0, U, V, n, err
own = lambda h0, U, hs, ok: [h for h in hs if np.isfinite(at(h0, U, h)[0]) and at(h0, U, h)[0] not in ok(h)]   # hours holding a value that isn't theirs
cells = lambda h0, U, h: int(np.isfinite(at(h0, U, h)).sum())
near = lambda x, y: abs(float(x) - y) < 1e-3   # NDBC's values pass through float32 (x 0.01 x 100): 67 reads 66.99999

# 11a: NDBC's window moves an hour between the axes request and the data request (the review's repro)
f = Radar(nd_end=E, roll=1); h0, U, V, n, err = radar_run(f, E - 1)
bad = own(h0, U, range(E - 6, E + 1), lambda h: (h % 10,))
check("11a NDBC alone, its window moved an hour after the axes were read: its reply is refused, no hour holds another hour's reading",
      err is None and not bad and np.isnan(at(h0, U, E)).all() and f.nd_data == [(E - 5, E + 1)], (bad, at(h0, U, E)[:3], f.nd_data))
f = Radar(cw=E - 1, nd_end=E, roll=1); h0, U, V, n, err = radar_run(f, E - 1)
check("11a NDBC an hour fresher but its window moved: refused, CoastWatch takes the hours (each its own), the newest stays empty",
      not own(h0, U, range(E - 6, E + 1), lambda h: (20.0,)) and at(h0, U, E - 1)[0] == 20 and at(h0, U, E - 6)[0] == 20 and np.isnan(at(h0, U, E)).all(),
      [at(h0, U, h)[0] for h in range(E - 6, E + 1)])
f = Radar(cw=E - 1, nd_end=E, roll=1); h0, U, V, n, err = radar_run(f, None)
check("11a cold start (no kept record), NDBC fresher with a moved window: no NDBC reading anywhere, CoastWatch fills the 48 days",
      err is None and np.nanmax(U) == 20 and np.nanmin(U) == 20 and np.isfinite(U[:-1, 0]).all() and np.isnan(at(h0, U, E)).all(), (err, np.nanmax(U) if U is not None else None))
f = Radar(nd_end=E, roll=1); h0, U, V, n, err = radar_run(f, None)
check("11a cold start from NDBC alone with a moved window: nothing is recorded under the wrong hours (the build keeps its last forecast)",
      err is not None and U is None, (err, None if U is None else own(h0, U, range(E - 6, E + 1), lambda h: (nd(h),))))

# 11b: an omitted suffix. The kept record ends at E-1; both sources list E; CoastWatch (first on a tie) answers 200 through E-1
f = Radar(cw=E, cw_end=E - 1, nd_end=E); h0, U, V, n, err = radar_run(f, E - 1)
check("11b the hour CoastWatch left out (E) comes from NDBC, which lists it", near(at(h0, U, E)[0], nd(E)) and near(-at(h0, V, E)[0], nd(E)), (at(h0, U, E)[0], f.nd_data))
check("11b ...in one NDBC data request, for E alone", f.nd_data == [(E, E)], f.nd_data)
check("11b ...the hours CoastWatch sent stay CoastWatch's", all(at(h0, U, h)[0] == 20 for h in range(E - 6, E)), [at(h0, U, h)[0] for h in range(E - 6, E)])
f = Radar(cw=E, cw_end=E - 1, nd_end=E - 1); h0, U, V, n, err = radar_run(f, E - 1)
check("11b a spare that doesn't list E isn't asked for it", f.nd_data == [] and np.isnan(at(h0, U, E)).all(), f.nd_data)

# 11c: hours a source SENT, blank or thin, and earlier withdrawals, are never refilled
f = Radar(cw=E, blank={E}, thin={E - 1}, nd_end=E); h0, U, V, n, err = radar_run(f, E - 1)
check("11c an hour sent empty stays empty, one sent thin keeps its one cell, and NDBC isn't asked for data",
      np.isnan(at(h0, U, E)).all() and cells(h0, U, E - 1) == 1 and f.nd_data == [], (cells(h0, U, E), cells(h0, U, E - 1), f.nd_data))
f = Radar(cw=E, cw_end=E - 1, thin={E - 1}, nd_end=E); h0, U, V, n, err = radar_run(f, E - 1)
check("11c left-out E comes from NDBC while the thin E-1 CoastWatch sent isn't topped up",
      near(at(h0, U, E)[0], nd(E)) and cells(h0, U, E - 1) == 1 and f.nd_data == [(E, E)], (at(h0, U, E)[0], cells(h0, U, E - 1), f.nd_data))
f = Radar(cw=E, cw_end=E - 4, nd_end=E); h0, U, V, n, err = radar_run(f, E - 1, cache_blank={E - 3})
check("11c the kept record's hours aren't asked again: E-3 (withdrawn earlier) stays empty, E-2 and E-1 keep theirs, only E from NDBC",
      np.isnan(at(h0, U, E - 3)).all() and at(h0, U, E - 2)[0] == (E - 2) % 10 and at(h0, U, E - 1)[0] == (E - 1) % 10 and near(at(h0, U, E)[0], nd(E)) and f.nd_data == [(E, E)],
      ([at(h0, U, h)[0] for h in range(E - 3, E + 1)], f.nd_data))

# 11d: a reply's u and v must be on the hours and grid lines asked for, and alike
f = Radar(cw=E - 1, nd_end=E, v_off=1); h0, U, V, n, err = radar_run(f, E - 1)
check("11d NDBC's v for other hours than its u: refused, CoastWatch takes the hours", np.isnan(at(h0, U, E)).all() and np.isnan(at(h0, V, E)).all()
      and at(h0, U, E - 1)[0] == 20 and at(h0, V, E - 1)[0] == -10, (at(h0, U, E)[0], at(h0, V, E)[0], at(h0, V, E - 1)[0]))
f = Radar(cw=E, cw_end=E - 1, nd_end=E, v_off=1); h0, U, V, n, err = radar_run(f, E - 1)
check("11d ...the same as the spare for a left-out hour: not used", np.isnan(at(h0, U, E)).all() and np.isnan(at(h0, V, E)).all() and f.nd_data == [(E, E)], (at(h0, V, E)[0], f.nd_data))
f = Radar(cw=E - 1, nd_end=E, reply_lat=True); h0, U, V, n, err = radar_run(f, E - 1)
check("11d NDBC's reply on other lat lines than its own axes (the same count): refused", np.isnan(at(h0, U, E)).all() and at(h0, U, E - 1)[0] == 20, at(h0, U, E)[0])
f = Radar(cw=E - 1, nd_end=E, grid_lat=True); h0, U, V, n, err = radar_run(f, E - 1)
check("11d NDBC's grid a cell off the record's (the same count): not mixed in", np.isnan(at(h0, U, E)).all() and at(h0, U, E - 1)[0] == 20, at(h0, U, E)[0])
f = Radar(cw=E, cw_end=E - 1, nd_end=E, grid_lat=True); h0, U, V, n, err = radar_run(f, None)
check("11d cold start: the spare on other grid lines isn't mixed into CoastWatch's record", err is None and np.isnan(at(h0, U, E)).all() and np.nanmax(U) == 20, (err, f.nd_data))

# 11f: a grid's axes must be nonempty, finite and 1-D, the record's within 1e-3 degrees, cached or incoming (review of 15dfcae5:
# a warm 3x3 CoastWatch reply shifted +0.054 degrees with one NaN latitude passed a max-difference test and was stored)
assert near(nd(E), 67)
bad = FLAT + 0.054; bad[1] = np.nan
f = Radar(cw=E, nd_end=E, cw_lat=bad); h0, U, V, n, err = radar_run(f, E - 1)
check("11f CoastWatch's reply shifted +0.054 degrees with a NaN latitude: refused, NDBC (healthy) takes the hours, E reads 67",
      err is None and near(at(h0, U, E)[0], 67) and all(near(at(h0, U, h)[0], nd(h)) for h in range(E - 6, E + 1)) and f.nd_data == [(E - 6, E)],
      (err, [at(h0, U, h)[0] for h in range(E - 6, E + 1)], f.nd_data))
nanlat = FLAT.copy(); nanlat[1] = np.nan
f = Radar(cw=E, nd_end=E, cw_lat=nanlat); h0, U, V, n, err = radar_run(f, E - 1)
check("11f CoastWatch's reply with a NaN latitude (unshifted): refused, NDBC takes the hours", err is None and near(at(h0, U, E)[0], 67) and f.nd_data == [(E - 6, E)], (err, at(h0, U, E)[0], f.nd_data))
f = Radar(cw=E, nd_end=E, cw_lat=bad); h0, U, V, n, err = radar_run(f, None)
check("11f cold start: the shifted NaN-latitude CoastWatch reply doesn't set the record's grid; NDBC fills it, no 20 anywhere",
      err is None and near(at(h0, U, E)[0], 67) and not np.any(np.abs(U[np.isfinite(U)] - 20) < 1e-3), (err, None if U is None else at(h0, U, E)[0]))
for what, kw in (("a NaN latitude", dict(cache_lat=nanlat)), ("a 2-D latitude", dict(cache_lat=FLAT[None, :])),
                 ("8 cells an hour on a 3x3 grid", dict(cache_cells=8))):
    f = Radar(cw=E, nd_end=E)
    try: h0, U, V, n, err = radar_run(f, E - 1, **kw)
    except Exception as ex: h0, U, V, n, err = None, None, None, Counter(), ex   # (record() let it out: not a RuntimeError)
    check(f"11f a kept record with {what} is not used: a cold start from CoastWatch (its 20 everywhere, no kept value)",
          err is None and U is not None and np.nanmax(U) == 20 and np.nanmin(U) == 20 and n[PF] == 1 + math.ceil(TT / 96), (err, None if U is None else (np.nanmin(U), np.nanmax(U)), dict(n)))

# 11g: NDBC's reply times are compared to the seconds its axes listed, not only their hour bins (review of 15dfcae5: u's and v's
# maps both +1800 s, within the hour asked for, passed)
f = Radar(cw=E - 1, nd_end=E, t_off_s=1800); h0, U, V, n, err = radar_run(f, E - 1)
check("11g NDBC's u and v both half an hour off the times its axes listed: refused, CoastWatch takes the hours, E stays empty",
      err is None and np.isnan(at(h0, U, E)).all() and np.isnan(at(h0, V, E)).all() and at(h0, U, E - 1)[0] == 20, (err, at(h0, U, E)[0], at(h0, U, E - 1)[0]))
f = Radar(cw=E, cw_end=E - 1, nd_end=E, t_off_s=1800); h0, U, V, n, err = radar_run(f, E - 1)
check("11g ...the same as the spare for a left-out hour: asked once, not used", np.isnan(at(h0, U, E)).all() and f.nd_data == [(E, E)], (at(h0, U, E)[0], f.nd_data))

# 11e: requests per grid, every mode, as polite counts them (failures and get()'s retry included). The healthy modes are what
# tools/test_polite_fetch.py section 7 derives for forecast_currents.py (warm: listing + 1 chunk; cold: listing + 13 chunks).
C = math.ceil(TT / 96)
MODES = [  # (mode, fake, kept record's end or None, requests per host for one grid)
    ("warm, tie (CoastWatch first)", lambda: Radar(cw=E, nd_end=E), E - 1, {PF: 2, ND: 2}),
    ("warm, NDBC an hour fresher", lambda: Radar(cw=E - 1, nd_end=E), E - 1, {PF: 1, ND: 3}),
    ("warm, CoastWatch short, NDBC spare", lambda: Radar(cw=E, cw_end=E - 1, nd_end=E), E - 1, {PF: 2, ND: 3}),
    ("warm, CoastWatch short, spare refuses", lambda: Radar(cw=E, cw_end=E - 1, nd_end=E, nd_data_down=True), E - 1, {PF: 2, ND: 3}),
    ("warm, NDBC fresher, window moved", lambda: Radar(cw=E - 1, nd_end=E, roll=1), E - 1, {PF: 2, ND: 3}),
    ("warm, NDBC down (alternate)", lambda: Radar(cw=E), E - 1, {PF: 2, ND: 2}),
    ("warm, CoastWatch down (primary)", lambda: Radar(nd_end=E), E - 1, {PF: 2, UP: 2, ND: 3}),
    ("warm, CoastWatch data refused", lambda: Radar(cw=E, nd_end=E, cw_data_down=True), E - 1, {PF: 3, UP: 2, ND: 3}),
    ("warm, NDBC fresher, NDBC data refused", lambda: Radar(cw=E - 1, nd_end=E, nd_data_down=True), E - 1, {PF: 2, ND: 4}),
    ("cold, tie (CoastWatch first)", lambda: Radar(cw=E, nd_end=E), None, {PF: 1 + C, ND: 2}),
    ("cold, NDBC an hour fresher", lambda: Radar(cw=E - 1, nd_end=E), None, {PF: 1, ND: 2 + C}),
    ("cold, NDBC fresher, window moved", lambda: Radar(cw=E - 1, nd_end=E, roll=1), None, {PF: C, ND: 3}),
    ("cold, NDBC down (alternate)", lambda: Radar(cw=E), None, {PF: 1 + C, ND: 2}),
    ("cold, CoastWatch down (primary)", lambda: Radar(nd_end=E), None, {PF: 2, UP: 2, ND: 2 + C}),
]
got_n, over = {}, []
for mode, mk, ce, want in MODES:
    h0, U, V, n, err = radar_run(mk(), ce); got_n[mode] = n
    if 2 * n[ND] > polite.BUDGET_BUILD[ND]: over.append(f"{mode}: {2 * n[ND]}")
    check(f"11e requests, {mode}: {dict(want)}", err is None and n == Counter(want), (err, dict(n)))
check("11e the healthy warm and cold modes ask what tools/test_polite_fetch.py derives for forecast_currents.py (per grid)",
      got_n["warm, tie (CoastWatch first)"] == Counter({PF: 2, ND: 2}) and got_n["cold, tie (CoastWatch first)"] == Counter({PF: 1 + math.ceil((FC.KEEP_DAYS * 24 + 1) / 96), ND: 2}))
print(f"     forecast_currents.py NDBC requests a build (both grids alike) over polite's budget of {polite.BUDGET_BUILD[ND]}, before currents.py's own: " + ("; ".join(over) or "none"))

# ---------- 12. the forecast's start hour is one the radar really covered (Dec 26, 2026) ----------
# The app judges a forecast by its own start hour and prints it, so that hour has to be real. The newest hour can hold a cell or two (not all in yet, or emptied by
# quality control). The readings (currents.py) skip an hour under a quarter of the best one's cells; the forecast took any hour with a single cell as its start.
def run_start(cells_last, days_thin=0):
    """main() on a made-up 2 km record of 120 cells whose newest hours hold only cells_last = [.., newest]; the water has run 25 cm/s off its usual since three covered hours before them.
    Returns how old the forecast says its start is, how old the reading made from the very same hours says it is, and the usual size of "what the water is doing now"."""
    lat, lon = np.round(np.linspace(32.5, 33.4, 10), 4), np.round(np.linspace(-118.6, -117.28, 12), 4); n = 120; T = FC.KEEP_DAYS * 24 + 1
    now_h = int(dt.datetime.now(dt.timezone.utc).timestamp() // FC.H); h0 = now_h - T + 1; rng = np.random.default_rng(1)
    U = (10 * np.cos(2 * np.pi * (h0 + np.arange(T)) / FC.TIDES[0])[:, None] + rng.normal(0, 3, (T, n)) + 5).astype("float32"); V = U * .5 + 3
    U[-3 - len(cells_last):] += 25
    for i, c in enumerate(cells_last): U[T - len(cells_last) + i, c:] = np.nan; V[T - len(cells_last) + i, c:] = np.nan
    LA, LO = np.meshgrid(lat, lon, indexing="ij"); LA, LO = LA.ravel(), LO.ravel()
    rows = [pd.DataFrame({"time": pd.Timestamp((h0 + i) * 3600, unit="s"), "latitude": LA[ok], "longitude": LO[ok], "water_u": U[i][ok] / 100, "water_v": V[i][ok] / 100})
            for i in range(T - 30, T) for ok in [np.isfinite(U[i])]]
    end = int(pd.Timestamp(CU.grid("2 km", pd.concat(rows))["nowEnd"]).timestamp() // 3600)
    real = FC.record, FC.GRIDS, FC.OUT
    with tempfile.TemporaryDirectory() as d:
        try:
            FC.record = lambda ds, la, lo, nh: (h0, lat, lon, U.copy(), V.copy()); FC.GRIDS = [("2 km", "test", (32.4, 33.6), (-118.7, -117.0))]; FC.OUT = os.path.join(d, "curfc.json")
            try: FC.main()
            except RuntimeError: return None, now_h - end, None
            g = json.load(open(FC.OUT)); assert g["t0h"] == g["grids"][0]["t0h"]; g = g["grids"][0]; P = np.frombuffer(base64.b64decode(g["p"]), "int8").reshape(-1, 26)
            return now_h - g["t0h"], now_h - end, float(np.median(P[1:, 2]))
        finally: FC.record, FC.GRIDS, FC.OUT = real
full = run_start([120]); check("12a every cell in: it starts at the newest hour, as the reading does", full[:2] == (0, 0), full)
for name, last, age in (("one cell in the newest hour", [1], 1), ("one cell in the newest two", [1, 1], 2), ("a cell or two for five hours", [2, 1, 1, 2, 1], 5), ("just under a quarter", [29], 1)):
    r = run_start(last); check(f"12b {name}: it starts {age} h back, at the hour the reading ends", r[:2] == (age, age), r)
    check(f"12b {name}: what the water is doing now is still in it", r[2] is not None and r[2] > .5 * full[2], (r[2], full[2]))
r = run_start([31]); check("12c over a quarter of the cells is an hour like any other", r[:2] == (0, 0), r)
r = run_start([1] * 19); check("12d no covered hour in the last 18: no forecast at all, not one that says it's fresh", r[0] is None, r)

# ---------- 13. how long each place has been silent when the forecast starts (spec: "Current arrows carried to the present hour") ----------
# One radar grid has one start hour, but a place in it may not have been heard for hours. The app needs to know, so the file says it per place.
def run_ago(silent):
    """main() on a made-up 2 km record of 120 cells; silent = {cell: hours since its last reading}. Returns (the hours by cell, which cells have a forecast, what the publish check says)."""
    lat, lon = np.round(np.linspace(32.5, 33.4, 10), 4), np.round(np.linspace(-118.6, -117.28, 12), 4); T = FC.KEEP_DAYS * 24 + 1; now_h = int(dt.datetime.now(dt.timezone.utc).timestamp() // FC.H); h0 = now_h - T + 1
    U = (10 * np.cos(2 * np.pi * (h0 + np.arange(T)) / FC.TIDES[0])[:, None] + np.random.default_rng(1).normal(0, 3, (T, 120)) + 5).astype("float32"); V = U * .5 + 3
    for c, h in silent.items(): U[T - h:, c] = np.nan; V[T - h:, c] = np.nan
    real = FC.record, FC.GRIDS, FC.OUT
    with tempfile.TemporaryDirectory() as d:
        try:
            FC.record = lambda ds, la, lo, nh: (h0, lat, lon, U.copy(), V.copy()); FC.GRIDS = [("2 km", "test", (32.4, 33.6), (-118.7, -117.0))]; FC.OUT = os.path.join(d, "curfc.json"); FC.main(); j = json.load(open(FC.OUT))
        finally: FC.record, FC.GRIDS, FC.OUT = real
    g = j["grids"][0]; ago = np.frombuffer(base64.b64decode(g["ago"]), "int8") if "ago" in g else None; return ago, np.frombuffer(base64.b64decode(g["p"]), "int8").reshape(-1, 26)[:, 0] != -128, j
import check as CK
quiet = {3: 1, 7: 5, 20: 12, 33: 13, 50: 30}; ago, has, j = run_ago(quiet); ok13 = ago is not None and len(ago) == 120
check("13a each place says how many hours it had been silent", ok13 and all(ago[c] == h for c, h in quiet.items() if has[c]) and all(ago[c] == 0 for c in range(120) if c not in quiet), ago is not None and ago.tolist())
check("13b (a place silent over a day has no forecast, one silent 13 hours still does)", has[33] and not has[50] and has[7], [bool(has[c]) for c in quiet])
bad = lambda v: [p for p in CK.check_curfc({**j, "grids": [{**j["grids"][0], "ago": v}]}) if "silent" in p]
check("13c the publish check takes it, and an older file without it", not [p for p in CK.check_curfc(j) if "silent" in p] and not [p for p in CK.check_curfc({**j, "grids": [{k: v for k, v in j["grids"][0].items() if k != "ago"}]}) if "silent" in p])
check("13d and refuses one of the wrong size, or that can't be read", bad(base64.b64encode(b"\0" * 119).decode()) and bad(5) and bad(base64.b64encode(b"\xff" * 120).decode()))
word = j["grids"][0]["ago"]   # Python skips a character outside the alphabet; the phone's atob() throws, and the app then has no hours at all
check("13e nor one the phone can't read, though Python can", bad(word[:4] + "*" + word[4:]) and bad(word[:4] + "-_" + word[4:]) and bad(word + "=" * 4) and bad(word[:4] + "\u00a0" + word[4:]))
the_p = j["grids"][0]["p"]; stray = CK.check_curfc({**j, "grids": [{**j["grids"][0], "p": the_p[:4] + "*" + the_p[4:]}]})
check("13f the forecast's own numbers the same", any("cell data" in x for x in stray) and not any("cell data" in x for x in CK.check_curfc(j)), stray)
# what the phone's setFc drops a grid for, the check refuses (review, Dec 28, 2026)
g0 = j["grids"][0]; N = g0["nx"] * g0["ny"]; B = lambda a: base64.b64encode(bytes(a)).decode(); wind = {"g": B([1] * (N * 8)), "grp": B([1] * N), "gq": .01, "w": [[[1.0, 2.0, 3.0, 4.0]] * 73]}
said = lambda **k: [x for x in CK.check_curfc({**j, "grids": [{**g0, "wind": wind, **k}]}) if "wind" in x or "cell data" in x]; okp = bytearray(base64.b64decode(the_p)); c0 = next(i for i in range(N) if okp[i * 26] != 128); holed = bytearray(okp); holed[c0 * 26 + 5] = 128
check("13g a good wind part passes", not said(), said())
for name, w in {"a stray character in g": {"g": wind["g"][:4] + "*" + wind["g"][4:]}, "one in grp": {"grp": wind["grp"][:4] + "*" + wind["grp"][4:]}, "a blank number": {"g": B([128] + [1] * (N * 8 - 1))}, "a group there is no wind for": {"grp": B([2] + [1] * (N - 1))}, "a null wind": {"w": [[[1.0, 2.0, None, 4.0]] * 73]}, "a short row": {"w": [[[1.0, 2.0]] * 73]}, "no scale": {"gq": 0}}.items():
    check(f"13g a wind part with {name} doesn't", bool(said(wind={**wind, **w})), said(wind={**wind, **w}))
check("13h a place with half its numbers doesn't pass, nor a wrong count of places", bool(said(p=B(holed))) and bool(said(cells=g0["cells"] + 1)), [said(p=B(holed)), said(cells=g0["cells"] + 1)])

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
