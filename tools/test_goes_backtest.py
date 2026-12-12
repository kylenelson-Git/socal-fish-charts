#!/usr/bin/env python3
"""Checks for tools/goes_backtest.py's own parts (no network, no map-builder run)."""
import datetime as dt, os, sys, tempfile
import numpy as np, pandas as pd
from scipy.io import netcdf_file
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import goes_backtest as gb

fails = 0
def check(name, ok, info=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {info}")); fails += not ok

def stamps(day, n=24):
    t0 = dt.datetime.fromisoformat(day + "T00:00:00+00:00").timestamp(); return np.array([t0 + 3600 * h for h in range(n)])

# windows of 6 sharp days, like a build
d = gb.drange("2026-05-15", "2026-05-27")
check("days_and_windows", len(d) == 13 and [len(w) for w in gb.windows(d)] == [6, 6, 1] and gb.windows(d)[1][0] == "2026-05-21")
check("l3s_url_grid", all(s in gb.l3s_url(gb.CW, "2026-06-01", "2026-06-10") for s in ("(34.51):1:(30.29)", "(-120.61):1:(-115.79)", "T12:00:00Z")))

# Pacific hours for the offsets-by-hour table: 04Z is 9 PM in summer (PDT), 05Z is 9 PM in winter (PST)
lh_s = gb.local_hours(stamps("2026-06-13")); lh_w = gb.local_hours(stamps("2026-12-10"))
check("local_hours", lh_s[4] == 21 and lh_s[12] == 5 and lh_w[5] == 21 and lh_w[13] == 5, (lh_s, lh_w))

# every hour shifted onto the polar map; an hour with under 200 shared pixels is dropped; a pixel needs 2+ looks
n = 30; polar = np.full((n, n), 20.0); polar[:, :5] = np.nan
G = np.full((3, n, n), np.nan); Q = np.zeros((3, n, n), int)
G[0] = 21.5; Q[0] = 5                                   # warm afternoon hour, everywhere
G[1] = 19.8; Q[1] = 5                                   # cool night hour, everywhere ...
G[1, :, 0] = np.nan; Q[1, :, 0] = 0                     # ... but column 0
G[2, :10, :10] = 25.0; Q[2, :10, :10] = 5               # 100 looks, 50 shared with the polar map: dropped
comp, offs = gb.allday_looks({"time": stamps("2026-06-13", 3), "sst": G, "ql": Q}, polar)
o = sorted(offs.values())
check("allday_offsets", len(offs) == 2 and abs(o[0] + 1.5) < 1e-9 and abs(o[1] - 0.2) < 1e-9, offs)
check("allday_composite", np.allclose(comp[:, 1:], 20.0) and np.isnan(comp[:, 0]).all(), comp[0, :3])

# the polar grid (212 x 242) onto the GOES grid (212 x 241), same corner, float32 coordinates as read from NetCDF
lat = np.round(34.51 - 0.02 * np.arange(212), 2); lonL = np.round(-120.61 + 0.02 * np.arange(242), 2); lonG = lonL[:241]
v = np.add.outer(np.arange(212.0), np.arange(242) / 1000.0); qq = np.full(v.shape, 5); qq[3, 4] = 4
A = gb.align({"lat": lat, "lon": lonL, "v": v, "q": qq}, lat.astype(np.float32).astype(float), lonG.astype(np.float32).astype(float))
check("align_grids", A.shape == (212, 241) and A[10, 20] == v[10, 20] and np.isnan(A[3, 4]))

# the builder's input files read back the way big_model.py reads them
tmp = tempfile.mkdtemp()
e = {"lat": lat[:3], "lon": lonL[:4], "v": np.array([[20.1, np.nan, 20.3, 20.4]] * 3), "q": np.array([[5, -128, 5, 0]] * 3)}
gb.write_l3s(os.path.join(tmp, "l.csv"), ["2026-06-01", "2026-06-02"], {"2026-06-01": e, "2026-06-02": e})
l = pd.read_csv(os.path.join(tmp, "l.csv"), skiprows=[1])
check("l3s_csv", list(l.columns) == ["time", "latitude", "longitude", "sea_surface_temperature", "quality_level"] and len(l) == 24
      and l.sea_surface_temperature.isna().sum() == 6 and set(l.quality_level) == {0, 5} and l.time.iloc[0] == "2026-06-01T12:00:00Z"
      and int(round((l.latitude.max() - l.latitude.min()) / 0.02)) + 1 == 3, l.head())
m = {"lat": lat[:2][::-1], "lon": lonL[:2], "v": np.array([[15.0, 15.5], [16.0, np.nan]]), "q": None}
gb.write_mur(os.path.join(tmp, "m.csv"), ["2026-06-01"], {"2026-06-01": m})
mm = pd.read_csv(os.path.join(tmp, "m.csv"), skiprows=[1])
check("mur_csv", list(mm.columns) == ["time", "latitude", "longitude", "analysed_sst"] and len(mm) == 4
      and mm.analysed_sst.isna().sum() == 1 and mm.time.iloc[0] == "2026-06-01T09:00:00Z", mm)
name = '"Santa Monica Basin - 33NM WSW of Santa Monica, CA"'
lines = ["station,longitude,latitude,time,WTMP,station_name", ",degrees_east,degrees_north,UTC,degree_C,",
         f"46025,-119.053,33.749,2026-06-01T00:00:00Z,18.2,{name}", f"46025,-119.053,33.749,2026-06-03T14:00:00Z,18.4,{name}",
         f"46025,-119.053,33.749,2026-06-03T14:10:00Z,18.5,{name}"]
nb = gb.write_buoys(os.path.join(tmp, "b.csv"), lines, "2026-06-01T00:00:00Z", "2026-06-03T14:00:00Z")
bb = pd.read_csv(os.path.join(tmp, "b.csv"), skiprows=[1])
check("buoy_csv", nb == 2 and len(bb) == 2 and bb.station_name.iloc[0].endswith("Santa Monica, CA"), bb)
sst = np.full((2, 3, 4), np.nan); sst[:, 1, 1] = 18.5
gb.write_goes(os.path.join(tmp, "g.nc"), lat[:3], lonG[:4], sst, np.where(np.isfinite(sst), 5, 0))
f = netcdf_file(os.path.join(tmp, "g.nc"), "r", mmap=False)
s2 = f.variables["sea_surface_temperature"].data.astype(float); q2 = f.variables["quality_level"].data; f.close()
good = (q2 == 5) & np.isfinite(s2) & (s2 > -50)
check("goes_file", good.sum() == 2 and abs(s2[good].mean() - 18.5) < 1e-4 and s2.shape == (2, 3, 4))

# a downloaded .nc's fill value (MUR's land: -7.768) becomes NaN, as in the CSVs the daily build reads
os.makedirs(os.path.join(tmp, "mur")); f = netcdf_file(os.path.join(tmp, "mur", "c.nc"), "w")
f.createDimension("time", 1); f.createDimension("latitude", 2); f.createDimension("longitude", 2)
f.createVariable("time", "f8", ("time",))[:] = [stamps("2026-06-01")[9]]
f.createVariable("latitude", "f4", ("latitude",))[:] = [30.3, 30.32]; f.createVariable("longitude", "f4", ("longitude",))[:] = [-120.6, -120.58]
vv = f.createVariable("analysed_sst", "f8", ("time", "latitude", "longitude")); vv._FillValue = -7.768000000000001; vv.units = b"degree_C"
vv[:] = np.array([[[15.0, -7.768000000000001], [16.0, 16.5]]]); f.close()
md = gb.load_daily(tmp, "mur", "analysed_sst")
check("fill_value_to_nan", list(md) == ["2026-06-01"] and np.isnan(md["2026-06-01"]["v"][0, 1]) and np.isfinite(md["2026-06-01"]["v"]).sum() == 3, md)

# the builder's weight rule (lowest RMS to 0.01; 0.75 wins ties), the scorecard numbers, the day-resampled range
check("pick_w", gb.pick_w({1.0: 0.40, 0.75: 0.40, 0.5: 0.41}) == 0.75 and gb.pick_w({1.0: 0.38, 0.75: 0.40, 0.5: 0.41}) == 1.0
      and gb.pick_w({1.0: 0.40, 0.75: 0.40, 0.5: 0.39}) == 0.5)
st = gb.stats([0.5, -1.5, 1.0, -0.2])
check("stats", st == {"n": 4, "within1": 75.0, "typical": 0.75, "rms": 0.94, "bias": -0.05}, st)
lo, hi = gb.boot_diff(np.array(["a"] * 50 + ["b"] * 50), np.zeros(100, bool), np.ones(100, bool), n=200)
check("boot_diff", lo == 100.0 and hi == 100.0, (lo, hi))
print("ALL PASS" if not fails else f"{fails} FAILED"); sys.exit(1 if fails else 0)
