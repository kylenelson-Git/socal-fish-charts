"""Does NOAA's West Coast forecast model (WCOFS) predict tomorrow's water temperature better than "same as today"?
Scores each daily model run of the past N days at every buoy in the chart box: persistence (today's buoy reading as tomorrow's),
today's reading plus the model's predicted change, and the raw model, 1 and 2 days ahead. December 2026 result (29 runs, 447
buoy-days): persistence 0.37°F typical miss vs 0.60°F with the model's change, correlation of predicted and real change 0.09,
so the app shows no temperature forecast. Re-run in spring/summer, when upwelling makes bigger, wind-driven changes.
Usage: python3 tools/check_wcofs_temps.py [days]   (needs network to opendap.co-ops.nos.noaa.gov and www.ndbc.noaa.gov)"""
import urllib.request, concurrent.futures as cf, numpy as np, pandas as pd, datetime as dt, os, json, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
CACHE = "/tmp/wcofs_cache"; os.makedirs(CACHE, exist_ok=True)
NDAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 30
E0, E1, X0, X1 = 194, 331, 228, 347
BASE = "https://opendap.co-ops.nos.noaa.gov/thredds/dodsC/NOAA/WCOFS/MODELS"
def url(run, f, var):
    return f"{BASE}/{run[:4]}/{run[4:6]}/{run[6:]}/wcofs.t03z.{run}.2ds.f{f:03d}.nc.ascii?{var}%5B0%5D%5B{E0}:{E1}%5D%5B{X0}:{X1}%5D"
def parse(txt, nd=3):
    rows = [[float(v) for v in l.split(',')[1:]] for l in txt.splitlines() if l.startswith('[')]
    return np.array(rows, dtype=float)
def fetch(run, f):
    fn = f"{CACHE}/{run}_{f:03d}.npy"
    if os.path.exists(fn): return np.load(fn)
    for attempt in range(3):
        try:
            txt = urllib.request.urlopen(url(run, f, "temp_sur"), timeout=120).read().decode()
            a = parse(txt); np.save(fn, a); return a
        except Exception as e: err = e
    raise err
# model runs: one per day, ending 2 days ago so the 2-day-ahead forecast can be scored
today = dt.datetime.now(dt.timezone.utc).date()
runs = [(today - dt.timedelta(days=k)).strftime("%Y%m%d") for k in range(NDAYS + 1, 1, -1)]
# grid of the box
g = {}
for v in ("lat_rho", "lon_rho", "mask_rho"):
    u = f"{BASE}/{runs[-1][:4]}/{runs[-1][4:6]}/{runs[-1][6:]}/wcofs.t03z.{runs[-1]}.2ds.f024.nc.ascii?{v}%5B{E0}:{E1}%5D%5B{X0}:{X1}%5D"
    g[v] = parse(urllib.request.urlopen(u, timeout=120).read().decode())
lat, lon, mask = g["lat_rho"], g["lon_rho"], g["mask_rho"]; print("box", lat.shape, "wet cells", int(mask.sum()))
FH = {0: [5, 11, 17, 23], 1: [29, 35, 41, 47], 2: [53, 59, 65, 71]}   # local days d, d+1, d+2 at 00/06/12/18 PST
jobs = [(r, f) for r in runs for k in FH for f in FH[k]]
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(lambda j: fetch(*j), jobs))
# buoys: daily means by PST day
bf = f"{CACHE}/buoys45.csv"
if not os.path.exists(bf):
    import ndbc
    from big_cfg import LON0, LON1, LAT0, LAT1
    open(bf, "w").write(ndbc.table(["station", "longitude", "latitude", "time", "WTMP", "station_name"], LON0, LON1, LAT0, LAT1, 45))
b = pd.read_csv(bf, skiprows=[1]).dropna(subset=["WTMP"])
b["t"] = pd.to_datetime(b.time) - pd.Timedelta(hours=8); b["day"] = b.t.dt.strftime("%Y%m%d")
daily = b.groupby(["station", "day"]).agg(n=("WTMP", "size"), f=("WTMP", lambda s: s.mean() * 9 / 5 + 32)).reset_index()
daily = daily[daily.n >= 12]
meta = b.groupby("station")[["latitude", "longitude"]].first()
cell = {}
for s, r in meta.iterrows():
    d2 = (lat - r.latitude) ** 2 + ((lon - r.longitude) * np.cos(np.radians(r.latitude))) ** 2
    d2[mask < .5] = np.inf; k = np.unravel_index(np.argmin(d2), d2.shape)
    km = np.sqrt(d2[k]) * 111
    if km < 6: cell[s] = k
print("buoys matched to model cells:", len(cell), "of", len(meta))
B = {(r.station, r.day): r.f for r in daily.itertuples()}
rows = []
for run in runs:
    W = {k: np.mean([fetch(run, f) for f in FH[k]], axis=0) * 9 / 5 + 32 for k in FH}
    d0 = dt.datetime.strptime(run, "%Y%m%d")
    for k in (1, 2):
        dk = (d0 + dt.timedelta(days=k)).strftime("%Y%m%d")
        for s, c in cell.items():
            if (s, run) in B and (s, dk) in B:
                b0, bk, w0, wk = B[(s, run)], B[(s, dk)], W[0][c], W[k][c]
                rows.append(dict(run=run, lead=k, station=s, persist=b0 - bk, delta=b0 + (wk - w0) - bk, raw=wk - bk, obs_change=bk - b0, model_change=wk - w0))
df = pd.DataFrame(rows)
rms = lambda x: float(np.sqrt(np.mean(np.square(x))))
for k in (1, 2):
    d = df[df.lead == k]
    print(f"lead {k} day: n={len(d)} | RMS °F persistence {rms(d.persist):.2f} | model change added {rms(d.delta):.2f} | raw model {rms(d.raw):.2f} (bias {d.raw.mean():+.2f})"
          f" | corr(model change, real change) {np.corrcoef(d.model_change, d.obs_change)[0, 1]:.2f} | real change typical {rms(d.obs_change):.2f}")
big = df[(df.lead == 1) & (df.obs_change.abs() >= .5)]
if len(big): print(f"days with a real change ≥0.5°F: n={len(big)} | persistence {rms(big.persist):.2f} vs model change {rms(big.delta):.2f}")
df.to_csv(f"{CACHE}/temps_scores.csv", index=False)
print("runs:", df.run.nunique(), "| by week (lead 1):"); df["wk"] = pd.to_datetime(df.run).dt.isocalendar().week
for w, d in df[df.lead == 1].groupby("wk"): print("  week", w, f"persist {rms(d.persist):.2f} model {rms(d.delta):.2f} corr {np.corrcoef(d.model_change, d.obs_change)[0,1]:.2f}")
