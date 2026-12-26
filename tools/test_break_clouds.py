"""Temperature breaks beside clouds (Dec 26, 2026). The chart's breaks (app.json "brk": the map's lines and Trip Plan's) may only
stand on water the sharp map saw.

The fault: under cloud the chart is NASA's blend plus the sharp map's nearest correction (big_model.py full()). Where the nearest clear
pixel changes from one clear patch to another the correction jumps, so smooth water got a steep edge, and big_export.py drew it.
No network: the real scripts run on made-up water in a throwaway folder.

The clouds move from day to day: the oldest day is cloudless and the next one is clear only where the newest is cloudy, so a break
allowed by another day's clear water shows up here.

  1  Smooth water (never steeper than 0.11 °F a nm, half of the 0.22 a break needs), clear in the northwest and southeast, cloud
     elsewhere: the chart's temperatures do jump under the cloud (1a, the control that gives this test teeth), and no break is drawn.
  2  The same water with a real front that runs from the clear patch into the cloud: the front is drawn where the sharp map saw it,
     as a cloudless day draws it, and nothing is drawn under the cloud (a streak only 4 pixels wide included) or anywhere else.
  3  Pinholes: one pixel in 42 lost, on a wide steep slope. The slope's outline is drawn as with none lost, not a ring around each hole.
  4  A sharp map with next to no clear water on any day (under the 30 pixels full() needs) can't make a chart that carries the
     sharp map's date: big_model.py stops, and the site keeps its last chart, as when the sharp map is missing.

    python3 tools/test_break_clouds.py            (about a minute; the gate: python3 tools/run_gate.py --only test_break_clouds.py)
"""
import datetime as dt, json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
from big_cfg import LON0, LAT0, LON1, LAT1, KX, KY, RES, NX, NY   # noqa: E402
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
NOW = dt.datetime.now(dt.timezone.utc)
DAYS = [(NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d") for n in range(3, 0, -1)]
work = Path(tempfile.mkdtemp(prefix="sd-breaks-"))

# ---------------- made-up water, °F ----------------
WAVE = 60.0; AMP = 0.075 * WAVE / (2 * np.pi)   # swells of temperature 60 nm long, 0.075 °F a nm at their steepest
FRONT = -119.5                                   # the real front's longitude: 2.5 °F across about 2 nm
east = lambda lon: (np.asarray(lon) - LON0) * KX / 1.852
north = lambda lat: (np.asarray(lat) - LAT0) * KY / 1.852
SLOPE = (-119.6, 20.0, 0.3)                      # the wide slope (3): where it starts, how many nm across, °F a nm
def water(lat, lon, sharp, front):
    """The sharp map's swells run east, the blend's run north: each smooth, and different, as the real two are. The blend sees the front softer."""
    if front == "slope": return 60 + (SLOPE[2] if sharp else 0.8 * SLOPE[2]) * np.clip(east(lon) - east(SLOPE[0]), 0, SLOPE[1])
    s = 62 + AMP * np.sin(2 * np.pi * (east(lon) if sharp else north(lat)) / WAVE)
    return s + (2.5 / (1 + np.exp(-(np.asarray(lon) - FRONT) / (0.01 if sharp else 0.06))) if front else 0)
def clear(lat, lon, k):   # what the sharp map saw on day k: at last a patch in the northwest and one in the southeast
    now = ((lat >= 32.9) & (lon <= -119.0)) | ((lat <= 32.2) & (lon >= -118.4))
    return (np.ones(lat.shape, bool), ~now, now)[k]
def pinholes(lat, lon, k):   # one pixel in 42 lost, each on its own, the same ones on every run
    a, b = np.floor(lat * 50 + 0.25).astype(int), np.floor(lon * 50 + 0.25).astype(int); return ~((a % 6 == 0) & ((b + a // 6 * 3) % 7 == 0))
def streak(lat, lon, k): return clear(lat, lon, k) & ~((k == 2) & (lat > 33.6) & (lat < 33.68))   # and a streak of cloud 4 pixels wide across the front: too wide to bridge
speck = lambda lat, lon, k: (abs(lat - 32.5) < 0.035) & (abs(lon + 118.9) < 0.035)   # 16 pixels
def grid_csv(path, var, lat0, lat1, lon0, lon1, hh, sharp, front, seen=None):
    la = np.round(np.arange(lat1, lat0 - 1e-9, -0.02), 4); lo = np.round(np.arange(lon0, lon1 + 1e-9, 0.02), 4)
    LA, LO = np.meshgrid(la, lo, indexing="ij"); v = (water(LA, LO, sharp, front) - 32) / 1.8
    end = ",5" if sharp else ""
    rows = lambda v: "\n".join(f"{t}{'NaN' if np.isnan(x) else format(x, '.3f')}{end}" for t, x in zip(at, v.ravel()))
    at = [f"{a:.2f},{o:.2f}," for a, o in zip(LA.ravel(), LO.ravel())]
    with open(path, "w") as f:
        f.write(f"time,latitude,longitude,{var}{',quality_level' if sharp else ''}\nUTC,degrees_north,degrees_east,degree_C{',' if sharp else ''}\n")
        for k, d in enumerate(DAYS): f.write(f"{d}T{hh}Z," + rows(np.where(seen(LA, LO, k), v, np.nan) if seen else v).replace("\n", f"\n{d}T{hh}Z,") + "\n")
BUOYS = [("46025", 33.749, -119.053), ("46047", 32.433, -119.533), ("46053", 34.248, -119.841), ("46054", 34.274, -120.459),
         ("46069", 33.67, -120.2), ("46258", 32.75, -117.5), ("46266", 32.957, -117.279), ("46268", 34.022, -118.578),
         ("46086", 32.499, -118.052), ("46219", 33.221, -119.882), ("46221", 33.855, -118.633), ("46232", 32.517, -117.425)]
def buoy_csv(path, front):
    t0 = NOW.replace(minute=0, second=0, microsecond=0)
    with open(path, "w") as f:
        f.write("station,longitude,latitude,time,WTMP,station_name\n,degrees_east,degrees_north,UTC,degree_C,\n")
        for h in range(96, 0, -1):
            for s, la, lo in BUOYS: f.write(f"{s},{lo},{la},{(t0 - dt.timedelta(hours=h)):%Y-%m-%dT%H:%M:%SZ},{(float(water(la, lo, True, front)) - 32) / 1.8:.2f},Buoy {s}\n")

def build(name, front, seen):
    """big_model.py and big_export.py, as daily.yml runs them, on one made-up sky."""
    d = work / name; (d / "in").mkdir(parents=True); (d / "site").mkdir()
    for f in ("b_sea.npy", "b_ds.npy", "b_dmain.npy", "b_U.npy", "b_depth.npy", "b_base.json"): os.symlink(PIPE / f, d / f)
    grid_csv(d / "in" / "m_mur.csv", "analysed_sst", LAT0, LAT1, LON0, LON1, "09:00:00", False, front)
    grid_csv(d / "in" / "m_l3s.csv", "sea_surface_temperature", LAT0 - 0.01, LAT1 + 0.01, LON0 - 0.01, LON1 + 0.01, "12:00:00", True, front, seen)
    buoy_csv(d / "in" / "m_buoy.csv", front)
    env = dict(os.environ, SFC_BLEND_FALLBACK="0", SFC_GOES="0", MPLBACKEND="Agg", OMP_NUM_THREADS="1")
    for step in ("big_model.py", "big_export.py"):
        r = subprocess.run([sys.executable, str(PIPE / step)], cwd=d, env=env, capture_output=True, text=True, timeout=600)
        if r.returncode: return {"step": step, "code": r.returncode, "log": (r.stdout + r.stderr)[-600:], "dir": d}
    data = {x["k"]: x["v"] for x in json.load(open(d / "site" / "data.json"))}
    return {"step": None, "code": 0, "brk": data["brk"], "steep": np.load(d / "b_gB.npy"), "SC": np.load(d / "b_SC.npy")[-1], "model": json.load(open(d / "b_model.json")), "dir": d}
def cells(lines):
    """Every tenth of a grid step along the lines: rows, columns and km."""
    I, J, W = [], [], []
    for l in lines:
        p = np.array(l)
        for (x0, y0), (x1, y1) in zip(p[:-1], p[1:]):
            km = np.hypot((x1 - x0) * KX, (y1 - y0) * KY); n = max(1, int(km / 0.1)); t = (np.arange(n) + 0.5) / n
            I += list((y0 + t * (y1 - y0) - LAT0) / RES); J += list((x0 + t * (x1 - x0) - LON0) / RES); W += [km / n] * n
    return np.clip(np.rint(I).astype(int), 0, NY - 1), np.clip(np.rint(J).astype(int), 0, NX - 1), np.array(W)

with ThreadPoolExecutor(3) as ex:
    S, F, C, N, W, H = ex.map(lambda a: build(*a), [("smooth", False, clear), ("front", True, streak), ("cloudless", True, None), ("specks", False, speck),
                                                             ("slope", "slope", None), ("pinholes", "slope", pinholes)])
sea = np.load(PIPE / "b_sea.npy"); off = sea & (np.load(PIPE / "b_ds.npy") > 0.6)
from scipy.ndimage import distance_transform_edt   # noqa: E402

# ---------------- 1. smooth water ----------------
if S["code"]: check("1_smooth_water_builds", False, S)
else:
    steep = float(np.nanmax(np.where(off, S["steep"], np.nan)))
    check("1a_control_the_chart_does_jump_under_the_cloud", steep >= 0.44, steep)
    i, j, w = cells(S["brk"])
    check("1b_smooth_water_no_break_is_drawn", S["brk"] == [], f"{len(S['brk'])} lines, {w.sum():.0f} km; the chart's steepest edge is {steep:.2f} °F a nm on water that is never over 0.11")

# ---------------- 2. a real front ----------------
if F["code"] or C["code"]: check("2_the_front_builds", False, (F, C))
else:
    seen = ~np.isnan(F["SC"]); i, j, w = cells(F["brk"]); lon = LON0 + j * RES
    away = np.abs(lon - FRONT) * KX > 5; under = distance_transform_edt(~seen)[i, j] > 1.5
    ci, cj, cw = cells(C["brk"]); drawn = np.zeros((NY, NX), bool); drawn[i, j] = True; near = distance_transform_edt(~drawn)[ci, cj] <= 2
    inside = distance_transform_edt(seen)[ci, cj] > 2   # the cloudless day's front, in water this sky's sharp map saw
    check("2a_control_the_cloudless_day_draws_the_front_on_both_sides", cw[inside].sum() > 100 and cw[~seen[ci, cj]].sum() > 100, (cw[inside].sum(), cw[~seen[ci, cj]].sum()))
    check("2b_the_front_the_sharp_map_saw_is_still_drawn", cw[inside & near].sum() >= 0.98 * cw[inside].sum(), (cw[inside & near].sum(), cw[inside].sum()))
    check("2c_nothing_is_drawn_away_from_the_front", w[away].sum() == 0, f"{w[away].sum():.0f} km")
    check("2d_nothing_is_drawn_under_the_cloud", w[under].sum() == 0, f"{w[under].sum():.0f} km")

# ---------------- 3. pinholes ----------------
if W["code"] or H["code"]: check("3_the_slope_builds", False, (W, H))
else:
    km = lambda b: round(float(cells(b["brk"])[2].sum()))
    lost = float((np.isnan(H["SC"]) & ~np.isnan(W["SC"])).sum() / (~np.isnan(W["SC"])).sum())
    check("3a_control_the_slope_is_drawn_and_some_water_is_lost", km(W) > 300 and lost > 0.015, (km(W), lost))
    check("3b_no_rings_around_lost_pixels", abs(km(H) - km(W)) <= 0.05 * km(W) and len(H["brk"]) <= len(W["brk"]) + 1, {"km": (km(H), km(W)), "lines": (len(H["brk"]), len(W["brk"]))})

# ---------------- 4. next to no clear water ----------------
check("4a_a_sharp_map_with_16_clear_pixels_stops_the_build", N["step"] == "big_model.py" and "clear pixels" in N["log"],
      N.get("log") or {"built a chart that says fromSharp": N["model"]["best"]["fromSharp"], "clear pixels a day": N["model"]["sharp_px"]})

shutil.rmtree(work, ignore_errors=True)
print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED:", fails)
sys.exit(1 if fails else 0)
