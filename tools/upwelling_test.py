"""The test behind the upwelling outlook (pipeline/wind.py): does NW wind at the San Clemente Basin buoy (46086) come with the
nearshore buoys cooling? Two years of hourly NOAA NDBC and Scripps CDIP readings from NOAA CoastWatch's ERDDAP.

Upwelling index: the offshore Ekman transport (m2/s per m of coast) for a coast running toward 145 deg (Dana Point to Point Loma),
from each hour's wind at the buoy, averaged by day. The water: the mean of six nearshore buoys' daily temperature (46254 Scripps
Nearshore, 46224 Oceanside Offshore, 46258 Mission Bay West, 46232 Point Loma South, 46253 San Pedro South, 46222 San Pedro),
change over 3 days with the season's drift (31-day running mean of that change) taken out.

Result, Dec 2024-Dec 2026: the wind of the 3 days BEFORE says nothing about the next 3 (r = 0.05); the wind DURING the 3 days
does (r = -0.36; -0.48 in March-June): index over 1 (a steady ~14 kn NW) -> the coast cooled 1.5 F on average, more than 1 F in
55% of cases; 0.6-1 -> about 0.5 F; under 0.4 -> no change. So the app shows a forecast: the NWS wind for the next 3 days.

    python3 tools/upwelling_test.py [ndbc.csv]     (downloads the two years when no file is given; about 50 MB)
"""
import subprocess, sys, tempfile
import numpy as np, pandas as pd

URL = ("https://coastwatch.pfeg.noaa.gov/erddap/tabledap/cwwcNDBCMet.csv?station,time,WSPU,WSPV,WTMP"
       "&station=~%22(46086%7C46254%7C46224%7C46242%7C46258%7C46232%7C46253%7C46222)%22&time%3E=2024-12-01T00:00:00Z&time%3C=2026-12-05T00:00:00Z")
path = sys.argv[1] if len(sys.argv) > 1 else tempfile.mktemp(suffix=".csv")
if len(sys.argv) < 2: subprocess.run(["curl", "-sS", "-m", "900", "-o", path, URL], check=True)
d = pd.read_csv(path, skiprows=[1]); d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); d["station"] = d.station.astype(str)
RHOA, CD, RHOW, F = 1.22, 1.3e-3, 1025.0, 2 * 7.292e-5 * np.sin(np.radians(32.8)); AL = np.radians(145.0)
w = d[(d.station == "46086") & d.WSPU.notna() & d.WSPV.notna()].set_index("t"); u, v = w.WSPU.astype(float), w.WSPV.astype(float)
h = (RHOA * CD * np.hypot(u, v) * (u * np.sin(AL) + v * np.cos(AL)) / (RHOW * F)).resample("1h").mean()
ui = h.resample("1D").mean().where(h.resample("1D").count() >= 18)
def daily(st):
    x = d[(d.station == st) & d.WTMP.notna()].set_index("t").WTMP.astype(float) * 9 / 5 + 32; hh = x.resample("1h").mean()
    return hh.resample("1D").mean().where(hh.resample("1D").count() >= 18)
SST = pd.DataFrame({s: daily(s) for s in ("46254", "46224", "46258", "46232", "46253", "46222")})
coast = SST.mean(axis=1).where(SST.notna().sum(axis=1) >= 3); ui = ui.reindex(coast.index)
past = ui.rolling(3, min_periods=3).mean(); ahead = past.shift(-3)
dn = coast.shift(-3) - coast; an = dn - dn.rolling(31, center=True, min_periods=15).mean()
for nm, x in (("wind of the 3 days before", past), ("wind during the 3 days", ahead)):
    m = x.notna() & an.notna(); print(f"{nm}: r = {np.corrcoef(x[m], an[m])[0, 1]:.2f} (n {int(m.sum())})")
m = ahead.notna() & an.notna(); q = pd.cut(ahead[m], [-9, 0.4, 0.6, 1.0, 9], labels=["under 0.4", "0.4-0.6", "0.6-1 (mild)", "over 1 (strong)"])
t = an[m].groupby(q, observed=False).agg(["mean", "count", lambda s: (s < -1).mean()]); t.columns = ["coast change F", "3-day spans", "cooled >1 F"]
print(t.round(2).to_string())
