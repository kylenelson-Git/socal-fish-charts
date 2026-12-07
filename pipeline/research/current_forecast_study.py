"""Can the app forecast surface currents? A hindcast study on the radar's own record.

The question a fisherman asks is "which way will the water run at my spot tomorrow morning, and how hard?". Three things are
known about surface currents in the Southern California Bight (see the README's notes for the papers):
  * a slow background flow (eddies, the coastal countercurrent, wind events) that changes over days,
  * the tide, part of which keeps a steady rhythm (predictable) and part of which doesn't,
  * a daily swing driven by the sea breeze, locked to the clock.
NOAA's ocean model (WCOFS) was tested here earlier and lost to "tomorrow looks like today". So this study tests forecasts built
from the HF radar's own history, the way search-and-rescue short-term prediction systems are: fit the steady tide and the daily
swing at every radar cell from the last weeks, carry the background forward (fading toward the monthly average), and add them up.

Does the wind forecast help? Wind does push the surface water (about a third of the variance off San Diego in Kim, Cornuelle
and Terrill 2010), so the study also fits how each cell answers to the wind (the last 6 hours and the last 24) and then forecasts
with the wind that really blew at the forecast time, a perfect wind forecast. That's the most a wind forecast could ever add:
if a perfect one adds little, a real one adds less.

Every forecast is made only from data before its start time, then scored against what the radar measured 1 to 72 hours later,
from many start times over the last month. Scores, by hours ahead:
  dir    of the cells where both forecast and radar run at least 3 cm/s along the coast, how often the forecast has the right
         way (uphill = toward 330 degrees true, or downhill). 50% is a coin toss.
  cover  how often the forecast commits (says 3 cm/s or more) when the radar ended up running 3 cm/s or more
  rms    vector error, cm/s          skill  1 - (error / error of the 3-hour "now" held still)^2
  class  right strength class (light under 0.3 kn, medium, strong 0.6 kn and up)

    python3 current_forecast_study.py DATA_DIR [days]      # downloads what DATA_DIR doesn't have yet (about 60 days by default)
"""
import datetime as dt, io, json, os, sys, time, urllib.request
import numpy as np
from scipy.io import netcdf_file

SERVERS = ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]
GRIDS = [("near", "ucsdHfrW2", (32.40, 33.62), (-118.70, -117.05), 2), ("all", "ucsdHfrW6", (30.30, 33.62), (-119.60, -115.80), 1)]
UA = {"User-Agent": "SoCalFishCharts-study/0.1 (github.com/kylenelson-Git/socal-fish-charts)"}
UPHILL = 330.0
TIDES = {"M2": 12.4206012, "S2": 12.0, "N2": 12.65834751, "K1": 23.93447213, "O1": 25.81933871}   # hours
FIT_DAYS, EVAL_DAYS, MAXLEAD = 30, 28, 72
LEADS = [1, 2, 3, 6, 9, 12, 18, 24, 30, 36, 48, 60, 72]
KN = 51.4444   # cm/s in a knot


def get(u, timeout=180, tries=3):
    err = None
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(4 * (a + 1))
    raise err


def download(ds, la, lo, stride, t0, t1, path):
    """Hourly u, v between t0 and t1 (UTC), in 4-day pieces; returns (times[h], lat, lon, u[t,y,x], v[t,y,x]) in cm/s."""
    if os.path.exists(path):
        z = np.load(path); return z["t"], z["lat"], z["lon"], z["u"], z["v"]
    step, parts, lat, lon = dt.timedelta(days=4), [], None, None
    a = t0
    while a <= t1:
        b = min(a + step - dt.timedelta(hours=1), t1)
        q = f"[({a:%Y-%m-%dT%H}:00:00Z):1:({b:%Y-%m-%dT%H}:00:00Z)][({la[0]}):{stride}:({la[1]})][({lo[0]}):{stride}:({lo[1]})]"
        raw = None
        for s in SERVERS:
            try: raw = get(f"{s}/griddap/{ds}.nc?water_u{q},water_v{q}".replace("[", "%5B").replace("]", "%5D")); break
            except Exception as e:  # noqa: BLE001
                print(f"  {s.split('/')[2]}: {e}", flush=True)
        if raw is None: raise RuntimeError(f"no server gave {ds} {a:%m-%d}")
        with netcdf_file(io.BytesIO(raw), mmap=False) as f:
            tt = np.array(f.variables["time"][:], dtype="int64"); lat = np.array(f.variables["latitude"][:]); lon = np.array(f.variables["longitude"][:])
            def var(n):
                v = f.variables[n]; x = np.array(v[:], dtype="float32"); fill = getattr(v, "_FillValue", None)
                if fill is not None: x[x == fill] = np.nan
                x[np.abs(x) > 5] = np.nan   # m/s: anything past 10 knots is junk
                return x * 100
            parts.append((tt, var("water_u"), var("water_v")))
        print(f"  {ds} {a:%m-%d} to {b:%m-%d}: {len(tt)} hours", flush=True)
        a = b + dt.timedelta(hours=1)
    t = np.concatenate([p[0] for p in parts]); u = np.concatenate([p[1] for p in parts]); v = np.concatenate([p[2] for p in parts])
    np.savez_compressed(path, t=t, lat=lat, lon=lon, u=u, v=v)
    return t, lat, lon, u, v


STATIONS = ["46086", "46025", "46047", "46069", "LJAC1", "ICAC1", "AGXC1"]


def winds(d, t0, t1, n):
    """{station: (lat, lon, PX[n], PY[n])}: hourly mean pseudo-stress (|w| w, toward east and north, m2/s2), NaN where missing."""
    path = os.path.join(d, "wind.csv")
    if not os.path.exists(path):
        q = f"station,latitude,longitude,time,WSPU,WSPV&station=~%22({'|'.join(STATIONS)})%22&time%3E={t0:%Y-%m-%dT%H}:00:00Z&time%3C={t1:%Y-%m-%dT%H}:00:00Z"
        open(path, "wb").write(get(f"{SERVERS[0]}/tabledap/cwwcNDBCMet.csv?{q}", 300))
    out, rows = {}, open(path).read().splitlines()[2:]
    acc = {}
    for r in rows:
        st, la, lo, tm, wu, wv = r.split(",")
        if wu in ("", "NaN") or wv in ("", "NaN"): continue
        h = int((dt.datetime.fromisoformat(tm.replace("Z", "+00:00")).timestamp() - t0.timestamp()) // 3600)
        if not 0 <= h < n: continue
        wu, wv = float(wu), float(wv); sp = (wu * wu + wv * wv) ** .5
        a = acc.setdefault(st, (float(la), float(lo), np.zeros(n), np.zeros(n), np.zeros(n))); a[2][h] += sp * wu; a[3][h] += sp * wv; a[4][h] += 1
    for st, (la, lo, sx, sy, k) in acc.items():
        with np.errstate(invalid="ignore", divide="ignore"): out[st] = (la, lo, np.where(k > 0, sx / k, np.nan), np.where(k > 0, sy / k, np.nan))
        print(f"  wind {st}: {int((k > 0).sum())} of {n} hours", flush=True)
    return out


def winds_fc(d, t0, n, wind):
    """Wind forecasts as they were issued, from Open-Meteo's archive of past model runs (research use): for each station,
    {k: (PX[n], PY[n])} pseudo-stress from the forecast made k days earlier (k = 1, 2, 3), scaled to the buoy's own wind speeds."""
    path = os.path.join(d, "wind_fc.json"); names = sorted(wind)
    if not os.path.exists(path):
        v = ",".join(f"wind_speed_10m{x},wind_direction_10m{x}" for x in ("", "_previous_day1", "_previous_day2", "_previous_day3")); js = []
        for k in names:   # one station at a time, gently: the free service limits how much one address asks for in a minute
            u = f"https://previous-runs-api.open-meteo.com/v1/forecast?latitude={wind[k][0]:.3f}&longitude={wind[k][1]:.3f}&hourly={v}&past_days=66&forecast_days=1&wind_speed_unit=ms&timezone=GMT"
            for a in range(6):
                try: js.append(json.loads(get(u, 120, 1))); break
                except Exception as e:  # noqa: BLE001
                    print(f"  forecast wind {k}: {e}; waiting", flush=True); time.sleep(40)
            else: raise RuntimeError("the wind forecast archive won't answer")
            time.sleep(12)
        json.dump(js, open(path, "w"))
    out, js = {}, json.load(open(path))
    for st, j in zip(names, js if isinstance(js, list) else [js]):
        h = j["hourly"]; idx = np.array([int((dt.datetime.fromisoformat(x + "+00:00").timestamp() - t0.timestamp()) // 3600) for x in h["time"]]); ok = (idx >= 0) & (idx < n)
        def series(x):
            sp = np.array([np.nan if a is None else a for a in h[f"wind_speed_10m{x}"]], dtype="float64"); di = np.deg2rad(np.array([np.nan if a is None else a for a in h[f"wind_direction_10m{x}"]], dtype="float64"))
            wu, wv = np.full(n, np.nan), np.full(n, np.nan); wu[idx[ok]] = (-sp * np.sin(di))[ok]; wv[idx[ok]] = (-sp * np.cos(di))[ok]
            return wu, wv
        ou = np.sign(wind[st][2]) * np.abs(wind[st][2]) ** .5   # back from pseudo-stress to a rough speed for the scale (the sign is unused)
        obs_sp = (wind[st][2] ** 2 + wind[st][3] ** 2) ** .25; m0u, m0v = series(""); mod_sp = np.hypot(m0u, m0v); both = np.isfinite(obs_sp) & np.isfinite(mod_sp)
        a = float((obs_sp[both] * mod_sp[both]).sum() / (mod_sp[both] ** 2).sum()) if both.sum() > 100 else 1.0
        out[st] = {}
        for k in (1, 2, 3):
            wu, wv = series(f"_previous_day{k}"); wu, wv = wu * a, wv * a; sp = np.hypot(wu, wv); out[st][k] = (sp * wu, sp * wv)
        e = np.hypot(out[st][1][0] - wind[st][2], out[st][1][1] - wind[st][3]); print(f"  forecast wind {st}: buoy/model speed {a:.2f}, day-1 pseudo-stress error {np.nanmedian(e):.1f} m2/s2 (median |stress| {np.nanmedian(np.hypot(wind[st][2], wind[st][3])):.1f})", flush=True)
    return out


def runmean(x, w, need):
    """Mean of the w hours ending at each hour (NaN-aware, NaN with fewer than need)."""
    ok = np.isfinite(x); c = np.concatenate([[0], np.cumsum(np.where(ok, x, 0))]); k = np.concatenate([[0], np.cumsum(ok)])
    i = np.arange(len(x)) + 1; j = np.maximum(i - w, 0); cnt = k[i] - k[j]
    with np.errstate(invalid="ignore", divide="ignore"): m = (c[i] - c[j]) / cnt
    m[cnt < need] = np.nan
    return m


def hourly(t, u, v, t0, n):
    """Onto a gap-free hourly axis starting at t0 (missing hours stay NaN); cells flattened."""
    idx = ((t - int(t0.timestamp())) // 3600).astype(int); ok = (idx >= 0) & (idx < n)
    U = np.full((n, u.shape[1] * u.shape[2]), np.nan, "float32"); V = U.copy()
    U[idx[ok]] = u[ok].reshape(ok.sum(), -1); V[idx[ok]] = v[ok].reshape(ok.sum(), -1)
    return U, V


def design(hours):
    cols = [np.ones_like(hours, dtype="float64")]
    for p in TIDES.values(): w = 2 * np.pi / p; cols += [np.cos(w * hours), np.sin(w * hours)]
    return np.stack(cols, 1)


def fit(A, Y):
    """Least squares per cell with gaps: Y[t, c] (NaN where missing) on A[t, p]. Returns coef[c, p] (NaN where too few hours)."""
    M = np.isfinite(Y); Y0 = np.where(M, Y, 0).astype("float64"); P = A.shape[1]
    AA = (A[:, :, None] * A[:, None, :]).reshape(len(A), P * P)
    N = (M.T.astype("float64") @ AA).reshape(-1, P, P) + 1e-6 * np.eye(P)
    b = Y0.T @ A
    coef = np.linalg.solve(N, b[:, :, None])[:, :, 0]
    coef[M.sum(0) < 0.4 * len(A)] = np.nan
    return coef


def nanmean(a, axis=0, need=1):
    n = np.isfinite(a).sum(axis); s = np.nansum(a, axis)
    with np.errstate(invalid="ignore", divide="ignore"): m = s / n
    m[n < need] = np.nan
    return m


def study(name, U, V, hours0, clat, clon, wind, wfc=None):
    """U, V [t, c] hourly cm/s; clat, clon [c]; wind from winds(). Rolling forecasts over the last EVAL_DAYS; returns the score table."""
    r = np.deg2rad(UPHILL); AL = U * np.sin(r) + V * np.cos(r); CR = U * np.cos(r) - V * np.sin(r)   # along the coast (uphill +) and across it
    keep = np.isfinite(AL).mean(0) >= 0.5; AL, CR, clat, clon = AL[:, keep], CR[:, keep], clat[keep], clon[keep]; T, C = AL.shape
    print(f"{name}: {C} cells with at least half their hours, {T} hours", flush=True)
    hrs = np.arange(T, dtype="float64") + hours0; A = design(hrs); utc = (np.arange(T) + int(hours0)) % 24
    first = T - EVAL_DAYS * 24 - MAXLEAD
    # each cell answers to its nearest wind station (holes filled from the next nearest): the last 6 hours and the last 24
    names = sorted(wind); slat = np.array([wind[k][0] for k in names]); slon = np.array([wind[k][1] for k in names])
    dist = np.hypot((clat[:, None] - slat[None]) * 60, (clon[:, None] - slon[None]) * 60 * np.cos(np.deg2rad(32.8))); order = np.argsort(dist, 1); grp = order[:, 0]
    WREG, WOBS, WFC = {}, {}, {}
    csum = lambda x: np.concatenate([[0.0], np.cumsum(np.nan_to_num(x))])
    for g in np.unique(grp):
        px, py = wind[names[g]][2].copy(), wind[names[g]][3].copy()
        for alt in np.argsort(np.hypot((slat - slat[g]) * 60, (slon - slon[g]) * 50))[1:]:
            hole = ~np.isfinite(px); px[hole], py[hole] = wind[names[alt]][2][hole], wind[names[alt]][3][hole]
        WREG[g] = np.nan_to_num(np.stack([runmean(px, 6, 3), runmean(py, 6, 3), runmean(px, 24, 12), runmean(py, 24, 12)], 1))
        WOBS[g] = (csum(px), csum(py))
        if wfc: WFC[g] = {k: (csum(wfc[names[g]][k][0]), csum(wfc[names[g]][k][1])) for k in (1, 2, 3)}
    def wreg_real(g, t0, t):   # the wind regressors at hour t as known at t0: measured up to t0, the forecast issued about then after it
        k = min(3, max(1, -(-(t - t0) // 24))); ox, oy = WOBS[g]; fx, fy = WFC[g][k]
        def mean(w):
            a = t - w + 1; m = min(t, t0)   # hours a..m measured, m+1..t forecast
            sx = (ox[m + 1] - ox[a] if m >= a else 0) + fx[t + 1] - fx[max(a, t0 + 1)]; sy = (oy[m + 1] - oy[a] if m >= a else 0) + fy[t + 1] - fy[max(a, t0 + 1)]
            return sx / w, sy / w
        return np.array([*mean(6), *mean(24)])
    methods = ["now3", "day25", "month", "tide+bg", "tide+bg48", "tide+bg96", "tide+day+bg96", "tideonly", "blend3", "blend6", "blend12", "wind(perfect)", "wind+blend6"] + (["wind(real fc)", "wind(real)+blend6", "wind(real x.7)+blend6", "wind(real x.5)+blend6", "wind(real x.3)+blend6"] if wfc else [])
    acc = {m: {L: np.zeros(8) for L in LEADS} for m in methods}   # n, se, both, agree, obs3, commit, cls_n, cls_ok
    tidefrac, fits = [], {}
    for t0 in range(first, T - MAXLEAD, 3):
        day = (t0 - first) // 24
        if day not in fits:   # the tide fit: once a day, from the 30 days before (never from the future)
            f0 = first + day * 24; w = slice(f0 - FIT_DAYS * 24, f0)
            ca, cc = fit(A[w], AL[w]), fit(A[w], CR[w])
            tide_a, tide_c = A @ ca.T - ca[:, 0], A @ cc.T - cc[:, 0]            # the steady tide alone, every hour
            # the same fit with the wind in it: tide + how the cell answers to the wind; what's left over is the background
            wa, wc = np.full((T, C), np.nan, "float32"), np.full((T, C), np.nan, "float32"); ea, ec = wa.copy(), wc.copy(); KW = {}
            for g, R in WREG.items():
                cells = np.where(grp == g)[0]; AW = np.concatenate([A, R], 1); P = A.shape[1]
                ka, kc = fit(AW[w], AL[w][:, cells]), fit(AW[w], CR[w][:, cells]); KW[g] = (cells, ka, kc, P)
                wa[:, cells], wc[:, cells] = AW @ ka.T, AW @ kc.T                                     # tide + mean + wind part, every hour
                ea[:, cells], ec[:, cells] = AL[:, cells] - wa[:, cells], CR[:, cells] - wc[:, cells]  # what neither explains
            fits = {day: (ca, cc, tide_a, tide_c, AL - tide_a, CR - tide_c, wa, wc, ea, ec, KW)}
            ta, tc = A[w] @ ca.T, A[w] @ cc.T; va = np.nanvar(AL[w], 0) + np.nanvar(CR[w], 0)
            vt = np.nanvar(np.where(np.isfinite(AL[w]), ta - ca[:, 0], np.nan), 0) + np.nanvar(np.where(np.isfinite(CR[w]), tc - cc[:, 0], np.nan), 0)
            vb = np.nanvar(nanmean(np.lib.stride_tricks.sliding_window_view(AL[w], 25, 0), -1, 13), 0) + np.nanvar(nanmean(np.lib.stride_tricks.sliding_window_view(CR[w], 25, 0), -1, 13), 0)
            with np.errstate(invalid="ignore", divide="ignore"): tidefrac.append((np.nanmedian(vt / va), np.nanmedian(vb / va)))
        ca, cc, tide_a, tide_c, res_a, res_c, wa, wc, ea, ec, KW = fits[day]
        past = slice(t0 - 24, t0 + 1); p3 = slice(t0 - 2, t0 + 1)
        bg_a, bg_c = nanmean(res_a[past], 0, 12), nanmean(res_c[past], 0, 12)   # the background now: 25 hours with the tide taken out
        now_a, now_c = nanmean(AL[p3], 0, 2), nanmean(CR[p3], 0, 2); day_a, day_c = nanmean(AL[past], 0, 12), nanmean(CR[past], 0, 12)
        mu_a, mu_c = ca[:, 0], cc[:, 0]
        e0_a, e0_c = now_a - nanmean(tide_a[p3], 0) - bg_a, now_c - nanmean(tide_c[p3], 0) - bg_c   # what the water is doing right now beyond tide + background
        e0_a, e0_c = np.nan_to_num(e0_a), np.nan_to_num(e0_c)
        eta_a, eta_c = nanmean(ea[past], 0, 12), nanmean(ec[past], 0, 12)                            # the background the wind doesn't explain
        w0_a, w0_c = np.nan_to_num(now_a - nanmean(wa[p3], 0) - eta_a), np.nan_to_num(now_c - nanmean(wc[p3], 0) - eta_c)
        # the daily swing the steady tide misses (sea breeze): by clock hour over the last 7 days, background removed
        wk = slice(t0 - 7 * 24, t0 + 1); ra = res_a[wk] - nanmean(res_a[wk], 0, 60); rc = res_c[wk] - nanmean(res_c[wk], 0, 60); hh = utc[wk]
        da = np.stack([nanmean(ra[hh == h], 0, 3) for h in range(24)]); dc = np.stack([nanmean(rc[hh == h], 0, 3) for h in range(24)])
        da, dc = np.nan_to_num(da), np.nan_to_num(dc)
        for L in LEADS:
            t = t0 + L; sl = slice(t - 1, t + 2); oa, oc = nanmean(AL[sl], 0, 2), nanmean(CR[sl], 0, 2)   # what happened: the 3-hour average around that time
            ta, tc = nanmean(tide_a[sl], 0), nanmean(tide_c[sl], 0); hd = [(utc[t] - 1) % 24, utc[t], (utc[t] + 1) % 24]
            f = {"now3": (now_a, now_c), "day25": (day_a, day_c), "month": (mu_a, mu_c), "tideonly": (ta + mu_a, tc + mu_c), "tide+bg": (ta + bg_a, tc + bg_c)}
            for tau in (48, 96):
                k = np.exp(-L / tau); f[f"tide+bg{tau}"] = (ta + mu_a + (bg_a - mu_a) * k, tc + mu_c + (bg_c - mu_c) * k)
            k = np.exp(-L / 96); f["tide+day+bg96"] = (ta + da[hd].mean(0) + mu_a + (bg_a - mu_a) * k, tc + dc[hd].mean(0) + mu_c + (bg_c - mu_c) * k)
            for tf in (3, 6, 12):   # ...plus what the water is doing right now, fading fast
                kf = np.exp(-L / tf); f[f"blend{tf}"] = (f["tide+bg96"][0] + e0_a * kf, f["tide+bg96"][1] + e0_c * kf)
            f["wind(perfect)"] = (nanmean(wa[sl], 0) + eta_a * k, nanmean(wc[sl], 0) + eta_c * k)   # the wind that really blew at that hour
            kf = np.exp(-L / 6); f["wind+blend6"] = (f["wind(perfect)"][0] + w0_a * kf, f["wind(perfect)"][1] + w0_c * kf)
            if wfc:   # the same, with the wind forecast as it was issued
                ra, rc = np.full(C, np.nan), np.full(C, np.nan); sh = {lam: (np.full(C, np.nan), np.full(C, np.nan)) for lam in (.7, .5, .3)}
                for g, (cells, ka, kc, P) in KW.items():
                    reg = wreg_real(g, t0, t); ra[cells] = A[t] @ ka[:, :P].T + ka[:, P:] @ reg; rc[cells] = A[t] @ kc[:, :P].T + kc[:, P:] @ reg
                    for lam, (xa, xc) in sh.items():   # a wind forecast is never perfect: lean part of the way back to the wind blowing now
                        mix = lam * reg + (1 - lam) * WREG[g][t0]; xa[cells] = A[t] @ ka[:, :P].T + ka[:, P:] @ mix; xc[cells] = A[t] @ kc[:, :P].T + kc[:, P:] @ mix
                f["wind(real fc)"] = (ra + eta_a * k, rc + eta_c * k); f["wind(real)+blend6"] = (ra + eta_a * k + w0_a * kf, rc + eta_c * k + w0_c * kf)
                for lam, (xa, xc) in sh.items(): f[f"wind(real x{str(lam)[1:]})+blend6"] = (xa + eta_a * k + w0_a * kf, xc + eta_c * k + w0_c * kf)
            for m, (fa, fc) in f.items():
                ok = np.isfinite(oa) & np.isfinite(oc) & np.isfinite(fa) & np.isfinite(fc)
                if not ok.any(): continue
                o_a, f_a = oa[ok], fa[ok]; se = (f_a - o_a) ** 2 + (fc[ok] - oc[ok]) ** 2
                both = (np.abs(o_a) >= 3) & (np.abs(f_a) >= 3); o3 = np.abs(o_a) >= 3
                so, sf = np.hypot(o_a, oc[ok]) / KN, np.hypot(f_a, fc[ok]) / KN; cls = lambda s: (s >= 0.3).astype(int) + (s >= 0.6)
                acc[m][L] += [ok.sum(), se.sum(), both.sum(), (np.sign(o_a[both]) == np.sign(f_a[both])).sum(), o3.sum(), (o3 & (np.abs(f_a) >= 3)).sum(), ok.sum(), (cls(so) == cls(sf)).sum()]
    out = {"cells": int(C), "tide_share_of_variance": round(float(np.nanmedian([x[0] for x in tidefrac])), 3), "background_share_of_variance": round(float(np.nanmedian([x[1] for x in tidefrac])), 3), "scores": {}}
    for m in methods:
        out["scores"][m] = {}
        for L in LEADS:
            n, se, both, agree, o3, commit, cn, cok = acc[m][L]; base = acc["now3"][L]
            if not n: continue
            rms = (se / n) ** .5; rms0 = (base[1] / base[0]) ** .5
            out["scores"][m][L] = {"dir": round(100 * agree / max(both, 1), 1), "cover": round(100 * commit / max(o3, 1), 1), "rms": round(float(rms), 2), "skill": round(float(1 - (rms / rms0) ** 2), 3), "class": round(100 * cok / cn, 1)}
    return out


def table(name, res):
    print(f"\n=== {name}: {res['cells']} cells. Steady tide = {100 * res['tide_share_of_variance']:.0f}% of the variance, 25-hour background = {100 * res['background_share_of_variance']:.0f}% ===")
    for key, label in (("dir", "right way along the coast, %"), ("cover", "commits when the water ran, %"), ("rms", "vector error, cm/s"), ("skill", "skill vs holding 'now'"), ("class", "right strength class, %")):
        print(f"-- {label}\n{'hours ahead':>16}" + "".join(f"{L:>7}" for L in LEADS))
        for m, s in res["scores"].items(): print(f"{m:>16}" + "".join(f"{s[L][key]:>7}" if L in s else "      -" for L in LEADS))


def main():
    d = sys.argv[1]; days = int(sys.argv[2]) if len(sys.argv) > 2 else FIT_DAYS + EVAL_DAYS + 4
    os.makedirs(d, exist_ok=True)
    end = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=6)
    stamp = os.path.join(d, "end.txt")
    if os.path.exists(stamp): end = dt.datetime.fromisoformat(open(stamp).read().strip())
    else: open(stamp, "w").write(end.isoformat())
    start = end - dt.timedelta(days=days); n = days * 24 + 1; hours0 = start.timestamp() / 3600
    res = {"start": start.isoformat(), "end": end.isoformat(), "fit_days": FIT_DAYS, "eval_days": EVAL_DAYS}
    wind = winds(d, start, end, n); wfc = winds_fc(d, start, n, wind)
    for name, ds, la, lo, stride in GRIDS:
        t, lat, lon, u, v = download(ds, la, lo, stride, start, end, os.path.join(d, f"{ds}.npz"))
        LA, LO = np.meshgrid(lat, lon, indexing="ij"); LA, LO = LA.ravel(), LO.ravel()
        U, V = hourly(t, u, v, start, n); res[name] = study(name, U, V, hours0, LA, LO, wind, wfc); table(name, res[name])
        if name == "all":   # the waters past the near-shore grid, on their own
            off = ~((LA >= 32.4) & (LA <= 33.62) & (LO >= -118.7) & (LO <= -117.05))
            res["offshore"] = study("offshore", U[:, off], V[:, off], hours0, LA[off], LO[off], wind, wfc); table("offshore", res["offshore"])
    json.dump(res, open(os.path.join(d, "study.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
