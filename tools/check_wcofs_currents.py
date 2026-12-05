"""Does NOAA's West Coast forecast model (WCOFS) predict tomorrow's surface current better than today's HF radar?
Daily-mean radar currents (NDBC's 6 km grid, every 3rd cell in the chart box) vs each model run's 1- and 2-day forecasts, scored on
what fishermen use: uphill or downhill (along 330°T), on days the current ran at least 3 cm/s. December 2026 result (29 runs):
1 day ahead, persistence right 89% vs model 61% (radar plus the model's change 81%); when the current really switched, the model
said the new direction 58% of the time and falsely predicted a switch on 39% of steady days. So the app shows no current forecast.
Usage: python3 tools/check_wcofs_currents.py [days]"""
import re, sys, os, urllib.request, urllib.parse, concurrent.futures as cf, datetime as dt, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
CACHE = "/tmp/wcofs_cache"; os.makedirs(CACHE, exist_ok=True)
NDAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 30
import currents as C
E0, E1, X0, X1, ST = 194, 331, 228, 347, 2
BASE = "https://opendap.co-ops.nos.noaa.gov/thredds/dodsC/NOAA/WCOFS/MODELS"
parse = lambda t: np.array([[float(v) for v in l.split(',')[1:]] for l in t.splitlines() if l.startswith('[')], dtype=float)
sel = lambda nm, e1=E1, x1=X1: f"{nm}%5B0%5D%5B{E0}:{ST}:{e1}%5D%5B{X0}:{ST}:{x1}%5D"
def get(u):
    for a in range(3):
        try: return urllib.request.urlopen(u, timeout=150).read().decode()
        except Exception as e: err = e
    raise err
def model(run, f):
    fn = f"{CACHE}/uv_{run}_{f:03d}.npz"
    if os.path.exists(fn): z = np.load(fn); return z["u"], z["v"]
    u = f"{BASE}/{run[:4]}/{run[4:6]}/{run[6:]}/wcofs.t03z.{run}.2ds.f{f:03d}.nc.ascii?" + sel("u_sur", x1=X1 - 1) + "," + sel("v_sur", e1=E1 - 1)
    t = get(u); blocks, cur = {}, None
    for l in t.splitlines():
        m = re.match(r"^([A-Za-z_][\w.]*)\[\d+\]", l)
        if m: cur = m.group(1).split(".")[-1]; blocks.setdefault(cur, []); continue
        if cur and l.startswith("["): blocks[cur].append([float(v) for v in l.split(",")[1:]])
    blocks = {k: np.array(v) for k, v in blocks.items() if v}
    U, V = blocks["u_sur"], blocks["v_sur"]
    n = min(U.shape[0], V.shape[0]), min(U.shape[1], V.shape[1]); U, V = U[:n[0], :n[1]], V[:n[0], :n[1]]
    np.savez(fn, u=U, v=V); return U, V
today = dt.datetime.now(dt.timezone.utc).date()
runs = [(today - dt.timedelta(days=k)).strftime("%Y%m%d") for k in range(NDAYS + 1, 1, -1)]
g = {}
for v in ("lat_rho", "lon_rho", "mask_rho", "angle"):
    g[v] = parse(get(f"{BASE}/{runs[-1][:4]}/{runs[-1][4:6]}/{runs[-1][6:]}/wcofs.t03z.{runs[-1]}.2ds.f024.nc.ascii?{v}%5B{E0}:{ST}:{E1}%5D%5B{X0}:{ST}:{X1}%5D"))
FH = {0: [5, 11, 17, 23], 1: [29, 35, 41, 47], 2: [53, 59, 65, 71]}
with cf.ThreadPoolExecutor(6) as ex: list(ex.map(lambda j: model(*j), [(r, f) for r in runs for k in FH for f in FH[k]]))
# radar: 31 days of hourly currents on every 3rd cell of NDBC's 6 km grid in the chart box
lat, lon, tm, scale, fill = C.ndbc_axes("hfradar_uswc_6km")
near = lambda a, v: int(np.abs(a - v).argmin())
j0, j1 = sorted((near(lat, 30.3), near(lat, 33.62))); i0, i1 = sorted((near(lon, -119.6), near(lon, -115.8)))
t1 = len(tm) - 1; t0 = t1 - (NDAYS + 1) * 24
s = f"[{t0}:1:{t1}][{j0}:3:{j1}][{i0}:3:{i1}]"
a = C.dap(C.fetch(f"{C.NDBC}/hfradar_uswc_6km.ascii?" + urllib.parse.quote(f"u{s},v{s}", safe=",:"), 600))
nt, ny, nx = t1 - t0 + 1, len(range(j0, j1 + 1, 3)), len(range(i0, i1 + 1, 3))
U, V = (np.where(a[k] == fill, np.nan, a[k] * scale).reshape(nt, ny, nx) for k in ("u.u", "v.v"))
times = pd.to_datetime(a["u.time"], unit="s", utc=True) - pd.Timedelta(hours=8)
plat, plon = lat[j0:j1 + 1:3], lon[i0:i1 + 1:3]
days = times.strftime("%Y%m%d"); R = {}
for d in sorted(set(days)):
    m = np.asarray(days == d)
    if m.sum() < 20: continue
    cnt = np.sum(~np.isnan(U[m]), axis=0)
    R[d] = (np.where(cnt >= 18, np.nanmean(U[m], axis=0), np.nan), np.where(cnt >= 18, np.nanmean(V[m], axis=0), np.nan))
print("radar days:", len(R), min(R), "to", max(R), "| points", ny * nx)
# match radar points to model wet cells
mlat, mlon, mask, ang = g["lat_rho"], g["lon_rho"], g["mask_rho"], g["angle"]
pts = []
for jj in range(ny):
    for ii in range(nx):
        d2 = (mlat - plat[jj]) ** 2 + ((mlon - plon[ii]) * np.cos(np.radians(plat[jj]))) ** 2; d2[mask < .5] = np.inf
        k = np.unravel_index(np.argmin(d2), d2.shape)
        if np.sqrt(d2[k]) * 111 < 8: pts.append((jj, ii, k))
print("radar points matched to the model:", len(pts))
up = np.radians(C.UPHILL); along = lambda u, v: u * np.sin(up) + v * np.cos(up)
def mday(run, k):
    us, vs = zip(*[model(run, f) for f in FH[k]]); u, v = np.mean(us, axis=0), np.mean(vs, axis=0)
    n = min(u.shape[0], ang.shape[0]), min(u.shape[1], ang.shape[1]); u, v, A = u[:n[0], :n[1]], v[:n[0], :n[1]], ang[:n[0], :n[1]]
    return u * np.cos(A) - v * np.sin(A), u * np.sin(A) + v * np.cos(A)   # grid axes -> east, north
rows = []
for run in runs:
    d0 = dt.datetime.strptime(run, "%Y%m%d"); W = {k: mday(run, k) for k in FH}
    for k in (1, 2):
        dk = (d0 + dt.timedelta(days=k)).strftime("%Y%m%d")
        if run not in R or dk not in R: continue
        for jj, ii, c in pts:
            if c[0] >= W[k][0].shape[0] or c[1] >= W[k][0].shape[1]: continue
            r0 = along(R[run][0][jj, ii], R[run][1][jj, ii]); rk = along(R[dk][0][jj, ii], R[dk][1][jj, ii])
            m0 = along(W[0][0][c], W[0][1][c]); mk = along(W[k][0][c], W[k][1][c])
            if np.isnan(r0) or np.isnan(rk) or np.isnan(mk): continue
            rows.append(dict(run=run, lead=k, r0=r0 * 100, rk=rk * 100, m0=m0 * 100, mk=mk * 100))
df = pd.DataFrame(rows); df = df[(df.mk.abs() < 300) & (df.m0.abs() < 300)]; print("pairs:", len(df))   # drop the model's no-data placeholders
for k in (1, 2):
    d = df[(df.lead == k)]; s = d[d.rk.abs() >= 3]   # leave out near-slack days, where "uphill or downhill" is a coin flip
    print(f"lead {k}: n={len(d)} | uphill/downhill right (|current| ≥ 3 cm/s, n={len(s)}): persistence {np.mean(np.sign(s.r0) == np.sign(s.rk)):.0%}, model {np.mean(np.sign(s.mk) == np.sign(s.rk)):.0%}, radar+model change {np.mean(np.sign(s.r0 + s.mk - s.m0) == np.sign(s.rk)):.0%}"
          f" | RMS cm/s persistence {np.sqrt(np.mean((d.r0 - d.rk) ** 2)):.1f}, model {np.sqrt(np.mean((d.mk - d.rk) ** 2)):.1f}, radar+change {np.sqrt(np.mean((d.r0 + d.mk - d.m0 - d.rk) ** 2)):.1f} | corr model vs radar {np.corrcoef(d.mk, d.rk)[0, 1]:.2f}")
    flips = d[(np.sign(d.r0) != np.sign(d.rk)) & (d.rk.abs() >= 3) & (d.r0.abs() >= 3)]
    if len(flips): print(f"   days the current switched direction (n={len(flips)}): model called the new direction {np.mean(np.sign(flips.mk) == np.sign(flips.rk)):.0%}")
df.to_csv(f"{CACHE}/currents_scores.csv", index=False)
