#!/usr/bin/env python3
"""GOES-West fills the temperature map's cloud gaps (spec: "Trial: GOES-West water temperature in summer cloud gaps", Dec 11,
2026, the Build list). pipeline/goes_fill.py: GOES-West's looks on the polar map's grid, a UTC day's hours, and each hour
matched to the polar map before the hours are averaged, checked against the math the back-test scored (tools/goes_backtest.py).
pipeline/goes.py: what it asks NOAA for, when a day counts as final, which days it downloads, a failed or broken download, the
time budget, a server that failed earlier, the off switch, pruning, and that it never raises.
usage: python3 tools/test_goes_fill.py"""
import datetime as dt, json, os, sys, tempfile
from pathlib import Path
import numpy as np
from scipy.io import netcdf_file

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); sys.path.insert(0, str(ROOT / "tools"))
import goes_fill as GF, goes as G, goes_backtest as BT

fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name} {info}")

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 11, 19, 0, tzinfo=UTC)
F = lambda c: c * 9 / 5 + 32

# ---------- 1. GOES-West's looks on the polar map's grid (deg F, best quality only) ----------
la0, lo0, R, ny, nx = 30.29, -120.61, 0.02, 6, 7
glat = np.array([30.39, 30.37, 30.35, 30.33, 30.31, 30.29], np.float32).astype(float)   # north to south, as ERDDAP sends it
glon = (-120.61 + 0.02 * np.arange(6)).astype(np.float32).astype(float)                # one column short of the polar grid
sst = np.full((2, 6, 6), -327.68); ql = np.full((2, 6, 6), -128)
sst[0, 0, 0], ql[0, 0, 0] = 20.0, 5            # north-west corner, best quality
sst[0, 5, 5], ql[0, 5, 5] = 21.0, 4            # below best quality: dropped
sst[1, 5, 0], ql[1, 5, 0] = 19.0, 5            # south-west corner, the other hour
looks = GF.looks_on_grid(sst, ql, glat, glon, la0, lo0, R, ny, nx, F)
check("looks: hours x the polar map's grid", looks.shape == (2, ny, nx), looks.shape)
check("looks: the north-west look lands on the polar grid's top row, in deg F", abs(looks[0, 5, 0] - F(20.0)) < 1e-9, looks[0, 5, 0])
check("looks: the other hour's look lands south-west", abs(looks[1, 0, 0] - F(19.0)) < 1e-9, looks[1, 0, 0])
check("looks: below-best quality, fill values and the uncovered column stay empty",
      np.isnan(looks[0, 0, 5]) and int(np.isfinite(looks).sum()) == 2 and np.isnan(looks[:, :, 6]).all())
t0 = dt.datetime(2026, 6, 13, tzinfo=UTC).timestamp()
hrs = GF.day_hours(np.array([t0 - 3600, t0, t0 + 23 * 3600, t0 + 24 * 3600]), "2026-06-13")
check("day hours: only that UTC day's hours", hrs.tolist() == [False, True, True, False], hrs)

# ---------- 2. each hour matched to the polar map, then averaged (2+ looks a pixel) ----------
n = 30; polar = np.full((n, n), F(20.0)); polar[:, :5] = np.nan
H = np.full((3, n, n), np.nan)
H[0] = F(21.5)                          # a warm afternoon hour, everywhere
H[1] = F(19.8); H[1, :, 0] = np.nan     # a cool night hour, all but column 0
H[2, :10, :10] = F(25.0)                # 100 looks, 50 shared with the polar map: dropped
comp, offs = GF.hourly_composite(H, polar)
check("hourly: the warm hour is shifted down by its gap (2.7 F)", offs[0] is not None and abs(offs[0] + 2.7) < 1e-9, offs)
check("hourly: the cool hour is shifted up (0.36 F)", offs[1] is not None and abs(offs[1] - 0.36) < 1e-9, offs)
check("hourly: an hour sharing under 200 pixels with the polar map is dropped", offs[2] is None, offs)
check("hourly: the matched hours average to the polar map's level; one look isn't enough",
      np.allclose(comp[:, 1:], F(20.0)) and np.isnan(comp[:, 0]).all())

# ---------- 3. the same numbers as the back-test (tools/goes_backtest.py: deg C, on GOES-West's own grid) ----------
rng = np.random.default_rng(7)
sstC = 18 + rng.normal(0, 1, (5, 40, 40)); qlC = np.where(rng.random((5, 40, 40)) < 0.6, 5, 3)
polarC = 18 + rng.normal(0, 1, (40, 40)); polarC[rng.random((40, 40)) < 0.4] = np.nan
lat = np.round(30.29 + 0.02 * np.arange(40)[::-1], 2); lon = np.round(-120.61 + 0.02 * np.arange(40), 2)
bt_comp, bt_offs = BT.allday_looks({"time": np.array([t0 + 3600 * h for h in range(5)]), "sst": sstC, "ql": qlC}, polarC)
pc, po = GF.hourly_composite(GF.looks_on_grid(sstC, qlC, lat, lon, float(lat.min()), float(lon.min()), 0.02, 40, 40, F), F(polarC)[::-1])
check("same as the back-test: the composite", np.allclose(pc, F(bt_comp)[::-1], atol=1e-9, equal_nan=True))
check("same as the back-test: the hour offsets (deg F = 1.8 x deg C)",
      len(bt_offs) == 5 and all(o is not None and abs(o - 1.8 * b) < 1e-3 for o, b in zip(po, bt_offs.values())), (po, bt_offs))
check("same request as the back-test downloaded", G.url("2026-06-13") == BT.goes_url("2026-06-13"), G.url("2026-06-13"))

# ---------- 4. goes.py: when a day is final, and which days it downloads ----------
check("final: a UTC day counts 3 hours after it ends", G.final("2026-12-10", dt.datetime(2026, 12, 11, 3, 0, tzinfo=UTC))
      and not G.final("2026-12-10", dt.datetime(2026, 12, 11, 2, 59, tzinfo=UTC)) and not G.final("2026-12-11", NOW))

def nc(path, hours=2):   # a small file shaped like ERDDAP's
    f = netcdf_file(path, "w"); f.createDimension("time", hours); f.createDimension("latitude", 2); f.createDimension("longitude", 2)
    f.createVariable("time", "f8", ("time",))[:] = t0 + 3600 * np.arange(hours)
    f.createVariable("latitude", "f4", ("latitude",))[:] = [30.31, 30.29]; f.createVariable("longitude", "f4", ("longitude",))[:] = [-120.61, -120.59]
    f.createVariable("sea_surface_temperature", "f4", ("time", "latitude", "longitude"))[:] = 18.0
    f.createVariable("quality_level", "b", ("time", "latitude", "longitude"))[:] = 5; f.close()

def folder(days):
    d = Path(tempfile.mkdtemp())
    with open(d / "m_l3s.csv", "w") as f:
        f.write("time,latitude,longitude,sea_surface_temperature,quality_level\nUTC,degrees_north,degrees_east,degree_C,\n")
        for day in days: f.write(f"{day}T12:00:00Z,34.51,-120.61,NaN,0\n{day}T12:00:00Z,34.51,-120.59,15.2,5\n")
    return d

days = [f"2026-12-{k:02d}" for k in range(6, 12)]
d = folder(days)
nc(d / "goes_2026-12-06.nc"); nc(d / "goes_2026-12-07.nc"); nc(d / "goes_2026-11-30.nc"); nc(d / "goes_2026-12-03.nc")
json.dump({"2026-12-06": {"final": True, "hours": 24}, "2026-12-07": {"final": False, "hours": 20}, "2026-11-30": {"final": True}},
          open(d / "goes_status.json", "w"))
calls = []
def fake(u, path, timeout):
    calls.append(u)
    if "2026-12-08" in u: return False, "HTTP 500"
    if "2026-12-09" in u: raise RuntimeError("boom")
    nc(path, 24); return True, 24
rep = G.fetch_days(now=NOW, folder=str(d), getter=fake, dead=set())
got = sorted(x[0] for x in rep["got"]); bad = dict((x[0], x[1]) for x in rep["failed"])
st = json.load(open(d / "goes_status.json"))
check("plan: the polar map's days are read from m_l3s.csv", G.sharp_days(str(d / "m_l3s.csv")) == days)
check("plan: a final day already here isn't downloaded again; one fetched before it was final is",
      not any("2026-12-06" in u for u in calls) and any("2026-12-07" in u for u in calls), calls)
check("plan: missing days are downloaded", got == ["2026-12-07", "2026-12-10", "2026-12-11"], rep)
check("a failed download and a crashing one are reported, never raised, and leave no file",
      set(bad) == {"2026-12-08", "2026-12-09"} and "HTTP 500" in bad["2026-12-08"] and "boom" in bad["2026-12-09"]
      and not (d / "goes_2026-12-08.nc").exists() and not (d / "goes_2026-12-09.nc").exists(), bad)
check("status: today is not final (fetched again next run); yesterday is",
      st.get("2026-12-11", {}).get("final") is False and st.get("2026-12-10", {}).get("final") is True and st["2026-12-11"]["hours"] == 24, st)
check("prune: files more than 8 days old go, with their status; 8 days old stay",
      not (d / "goes_2026-11-30.nc").exists() and (d / "goes_2026-12-03.nc").exists() and "2026-11-30" not in st, sorted(os.listdir(d)))

d2 = folder(days); calls.clear()
r_budget = G.fetch_days(now=NOW, folder=str(d2), getter=fake, dead=set(), budget=0)
r_dead = G.fetch_days(now=NOW, folder=str(d2), getter=fake, dead={"coastwatch.pfeg.noaa.gov"})
check("no time left, or the server failed earlier this run: nothing is asked for", calls == [] and len(r_budget["failed"]) == 6
      and all("time" in x[1] for x in r_budget["failed"]) and all("earlier" in x[1] for x in r_dead["failed"]), (r_budget, r_dead))
os.environ["SFC_GOES"] = "0"; r_off = G.fetch_days(now=NOW, folder=str(d2), getter=fake, dead=set()); del os.environ["SFC_GOES"]
check("SFC_GOES=0: nothing is downloaded", calls == [] and "skipped" in r_off, r_off)
check("no polar map yet: skipped", "skipped" in G.fetch_days(now=NOW, folder=tempfile.mkdtemp(), getter=fake, dead=set()))

# ---------- 5. a download that isn't a GOES-West file is refused ----------
bad_file = d2 / "x.nc"; bad_file.write_text("<html>Error {code=500}</html>")
good_file = d2 / "y.nc"; nc(good_file, 3)
check("valid: an error page is refused; a real file counts its hours", G.valid(str(bad_file)) == (False, 0) and G.valid(str(good_file)) == (True, 3))

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
