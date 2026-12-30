"""Temperature model for the big chart. Inputs: in/m_mur.csv (MUR, 0.02 deg), in/m_l3s.csv (ACSPO 2 km), in/m_buoy.csv; b_* base layers.
Outputs: b_cube.npy, b_L.npy, b_SC.npy, b_bestF.npy, b_bg.npy, b_days.json, b_model.json"""
import base64, json, math, os, numpy as np, pandas as pd
from scipy.ndimage import distance_transform_edt
from scipy.interpolate import griddata, RegularGridInterpolator
from big_cfg import *
sea = np.load("b_sea.npy"); ds = np.load("b_ds.npy"); dmain = np.load("b_dmain.npy"); U = np.load("b_U.npy")
rep = {}
# ---------- MUR blend at 0.02 deg -> 0.01 grid ----------
m = pd.read_csv("in/m_mur.csv", skiprows=[1]); days = sorted(m.time.unique())
mla = np.sort(m.latitude.unique()); mlo = np.sort(m.longitude.unique()); cube = []
for t in days:
    g = F(m[m.time == t].pivot(index="latitude", columns="longitude", values="analysed_sst").reindex(index=mla, columns=mlo).values.astype(float))
    idx = distance_transform_edt(np.isnan(g), return_distances=False, return_indices=True); g = g[idx[0], idx[1]]
    cube.append(RegularGridInterpolator((mla, mlo), g, bounds_error=False, fill_value=None)(np.c_[LAT.ravel(), LON.ravel()]).reshape(NY, NX))
cube = np.array(cube); print("MUR days", [d[:10] for d in days])
# ---------- sharp ACSPO 2 km ----------
# SFC_BLEND_FALLBACK=1 and no in/m_l3s.csv (fetch.py found no copy young enough, and the blend and buoys are good): no sharp days.
# The chart is the newest blend day tuned to the buoys, and the hidden-buoy test runs on the blend's days with the blend alone (W 0).
BLEND_ONLY = os.environ.get("SFC_BLEND_FALLBACK") == "1" and not os.path.exists("in/m_l3s.csv")
if BLEND_ONLY:
    l = pd.DataFrame({"time": []}); sdays = []; la0, lo0, R = LAT0, LON0, 0.02
    ny = int(round((LAT1 - LAT0) / R)) + 1; nx = int(round((LON1 - LON0) / R)) + 1; print("NO SHARP MAP: the blend and the buoys alone")
else:
    l = pd.read_csv("in/m_l3s.csv", skiprows=[1]); sdays = sorted(l.time.unique())
    la0 = float(l.latitude.min()); lo0 = float(l.longitude.min()); R = 0.02
    ny = int(round((l.latitude.max() - la0) / R)) + 1; nx = int(round((l.longitude.max() - lo0) / R)) + 1
L = np.full((len(sdays), ny, nx), np.nan)
for t, g in l.groupby("time"):
    k = sdays.index(t); g = g[(g.quality_level == 5) & g.sea_surface_temperature.notna()]
    L[k, np.rint((g.latitude.values - la0) / R).astype(int), np.rint((g.longitude.values - lo0) / R).astype(int)] = F(g.sea_surface_temperature.values)
Lraw = L.copy()   # before the checks below: GOES-West's hours are matched to this, as in its back-test
def speckle(A):
    out = A.copy(); n = 0
    for i in range(ny):
        for j in range(nx):
            if np.isnan(A[i, j]): continue
            nb = [A[a, b] for a in range(max(0, i - 1), min(ny, i + 2)) for b in range(max(0, j - 1), min(nx, j + 2)) if (a, b) != (i, j) and not np.isnan(A[a, b])]
            if len(nb) >= 3 and abs(A[i, j] - np.median(nb)) > 1.0: out[i, j] = np.nan; n += 1
    return out, n
rep["sharp_px"] = {}; rep["speckle"] = {}
for k in range(len(sdays)):
    L[k], n = speckle(L[k]); rep["speckle"][sdays[k][:10]] = n; rep["sharp_px"][sdays[k][:10]] = int((~np.isnan(L[k])).sum())
# cloud edges: pixels touching a cloud gap, and pixels far colder than the blend, are usually cloud-contaminated
from scipy.ndimage import binary_dilation, label as _label
_PI, _PJ = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij"); _pla = la0 + _PI * R; _plo = lo0 + _PJ * R
_ci = np.clip(np.rint((_pla - LAT0) / RES).astype(int), 0, NY - 1); _cj = np.clip(np.rint((_plo - LON0) / RES).astype(int), 0, NX - 1)
_inside = (_pla >= LAT0) & (_pla <= LAT1) & (_plo >= LON0) & (_plo <= LON1)
Lsea = sea[_ci, _cj] & _inside; Lds = ds[_ci, _cj]
rep["cloud_edge"] = {}; rep["cold_vs_blend"] = {}
for k in range(len(sdays)):
    cl = Lsea & np.isnan(L[k]) & (Lds > 1.5); lb, nl = _label(cl)
    if nl: cl = np.isin(lb, 1 + np.nonzero(np.bincount(lb.ravel())[1:] >= 3)[0])
    ed = binary_dilation(cl, iterations=1) & ~np.isnan(L[k])
    mk = next((i for i, t in enumerate(days) if t[:10] == sdays[k][:10]), None)
    if mk is not None:
        mp = np.full((ny, nx), np.nan); ok = _inside & ~np.isnan(L[k])
        mp[ok] = [bil(cube[mk], a, b) for a, b in zip(_pla[ok], _plo[ok])]
        cold_edge = ed & ok & (L[k] < mp - 1.5); cold = ok & (L[k] < mp - 2.5) & ~cold_edge     # cold outliers: at cloud edges (1.5F) or anywhere (2.5F)
        rep["cloud_edge"][sdays[k][:10]] = int(cold_edge.sum()); rep["cold_vs_blend"][sdays[k][:10]] = int(cold.sum()); L[k][cold_edge | cold] = np.nan
    rep["sharp_px"][sdays[k][:10]] = int((~np.isnan(L[k])).sum())
print("sharp days", rep["sharp_px"], "speckle", rep["speckle"], "cold cloud-edge px dropped", rep["cloud_edge"], "cold vs blend dropped", rep["cold_vs_blend"])
# Keep the checked, same-day polar footprint before any gap filling.
observed = np.isfinite(L)
# ---------- GOES-West fills the sharp map's cloud gaps (Dec 11, 2026) ----------
# NOAA's geostationary GOES-West sees the Bight every hour (goes.py downloads each day's hours into in/goes_YYYY-MM-DD.nc).
# For each sharp day, every hour's best-quality looks are matched to that day's polar map, before its checks, on the pixels
# both see (200 or more), one offset per hour: against it GOES-West reads about 0.3 F cool near dawn and 1.4 F warm at 3 PM.
# The matched hours are averaged (2 or more looks a pixel, goes_fill.py), matched once more to the checked sharp map (one
# offset a day) and used only in its gaps, then get the same speckle and cold-vs-blend checks.
# Back-test (tools/goes_backtest.py, May 15-Sep 30 2026, 3,163 hidden-buoy predictions): where no polar satellite looked within
# 3 km of the hidden buoy, within 1 F went from 61.2% to 66.2% (95% range +1.9 to +8.3 points) and the typical miss from
# 0.72 to 0.65 F; all predictions 83.0% -> 83.1%; Nov 6-Dec 5: 97.0% -> 97.3%. The night-only fill tried first (9 PM-5 AM,
# one offset a day) didn't pass and is gone. SFC_GOES=0 turns this off.
from scipy.io import netcdf_file
from goes_fill import day_hours, looks_on_grid, hourly_composite
rep["goes"] = {}
if os.environ.get("SFC_GOES", "1") == "1":
    gdir = os.environ.get("SFC_GOES_DIR", "in")
    for k, sd in enumerate(sdays):
        path = os.path.join(gdir, f"goes_{sd[:10]}.nc")
        if not os.path.exists(path): rep["goes"][sd[:10]] = "no file"; continue
        try:
            f = netcdf_file(path, "r", mmap=False); sst = f.variables["sea_surface_temperature"].data.astype(float); q = f.variables["quality_level"].data
            glat = f.variables["latitude"].data.astype(float); glon = f.variables["longitude"].data.astype(float); gt = f.variables["time"].data.astype(float); f.close()
        except Exception as e:  # noqa: BLE001
            rep["goes"][sd[:10]] = f"unreadable: {e}"; continue
        mine = day_hours(gt, sd[:10])
        Gg, hoffs = hourly_composite(looks_on_grid(sst[mine], q[mine], glat, glon, la0, lo0, R, ny, nx, F), Lraw[k])
        used = sum(o is not None for o in hoffs)
        shared = ~np.isnan(L[k]) & ~np.isnan(Gg) & Lsea
        if shared.sum() < 200: rep["goes"][sd[:10]] = f"only {int(shared.sum())} pixels to match on ({used} hours)"; continue
        off = float(np.median(L[k][shared] - Gg[shared])); spread = float(np.median(np.abs(L[k][shared] - Gg[shared] - off)))
        gap = np.isnan(L[k]) & ~np.isnan(Gg) & Lsea
        cand = L[k].copy(); cand[gap] = Gg[gap] + off
        cand, _ = speckle(cand)
        mk = next((i for i, t in enumerate(days) if t[:10] == sd[:10]), None)
        if mk is not None:   # the same cold-vs-blend check the sharp map gets
            mp = np.full((ny, nx), np.nan); okp = _inside & gap & ~np.isnan(cand)
            mp[okp] = [bil(cube[mk], a, b) for a, b in zip(_pla[okp], _plo[okp])]
            cand[okp & (cand < mp - 2.5)] = np.nan
        added = gap & ~np.isnan(cand); L[k][added] = cand[added]
        rep["goes"][sd[:10]] = {"filled": int(added.sum()), "offset": round(off, 2), "spread": round(spread, 2), "shared": int(shared.sum()),
                                "hours": used, "hourOffsets": [None if o is None else round(o, 2) for o in hoffs]}
        rep["sharp_px"][sd[:10]] = int((~np.isnan(L[k])).sum())
    print("GOES-West fill:", {d: v if isinstance(v, str) else {x: v[x] for x in ("filled", "hours", "offset")} for d, v in rep["goes"].items()})
FY = (LAT - la0) / R; FX = (LON - lo0) / R
seen_days = []
def sharp01(Lk, direct):
    # Require the nearest pixel AND every contributor to be original observations.
    # A neighbouring GOES fill can influence interpolation even in a clear pixel.
    mixed = np.zeros(LAT.shape, bool)
    ni = np.rint(FY).astype(int); nj = np.rint(FX).astype(int); ok = (ni >= 0) & (ni < ny) & (nj >= 0) & (nj < nx)
    near = np.full(LAT.shape, np.nan); near[ok] = Lk[ni[ok], nj[ok]]
    i0 = np.floor(FY).astype(int); j0 = np.floor(FX).astype(int); ty = FY - i0; tx = FX - j0; s = np.zeros(LAT.shape); w = np.zeros(LAT.shape)
    for di, wy in ((0, 1 - ty), (1, ty)):
        for dj, wx in ((0, 1 - tx), (1, tx)):
            ii = i0 + di; jj = j0 + dj; okk = (ii >= 0) & (ii < ny) & (jj >= 0) & (jj < nx)
            v = np.full(LAT.shape, np.nan); v[okk] = Lk[ii[okk], jj[okk]]; ww = wy * wx * ~np.isnan(v); s += np.nan_to_num(v) * ww; w += ww
            mixed[okk] |= (ww[okk] > 0) & ~direct[ii[okk], jj[okk]]
    out = np.where(w > 0, s / np.maximum(w, 1e-12), near)
    out[np.isnan(near) | ~sea] = np.nan
    seen = np.isfinite(out) & ~mixed
    seen[ok] &= direct[ni[ok], nj[ok]]
    seen_days.append(base64.b64encode(np.packbits(seen)).decode())
    return out
SC = np.array([sharp01(L[k], observed[k]) for k in range(len(sdays))]).reshape(len(sdays), NY, NX)
PI, PJ = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij"); PLA = la0 + PI * R; PLO = lo0 + PJ * R
inb = (PLA >= LAT0) & (PLA <= LAT1 - RES) & (PLO >= LON0) & (PLO <= LON1 - RES)
def full(Lk, MUR):
    ok = ~np.isnan(Lk) & inb
    if ok.sum() < 30: return MUR.copy(), 0
    pts = np.c_[PLO[ok], PLA[ok]]; mv = np.array([bil(MUR, a, b) for a, b in zip(PLA[ok], PLO[ok])]); vals = Lk[ok] - mv
    Dl = griddata(pts, vals, (LON, LAT), method="linear"); Dn = griddata(pts, vals, (LON, LAT), method="nearest")
    return MUR + np.where(np.isnan(Dl), Dn, Dl), int(ok.sum())
# ---------- buoys ----------
bu = pd.read_csv("in/m_buoy.csv", skiprows=[1], low_memory=False)
bu["t"] = pd.to_datetime(bu.time).dt.tz_localize(None); bu["f"] = F(pd.to_numeric(bu.WTMP, errors="coerce")); bu["station"] = bu.station.astype(str)
bu = bu.dropna(subset=["f"]).sort_values("t")
meta = {s: (float(g.latitude.median()), float(g.longitude.median()), str(g.station_name.iloc[0])) for s, g in bu.groupby("station")}
meta = {s: v for s, v in meta.items() if s.isdigit() and LAT0 + 0.01 < v[0] < LAT1 - 0.01 and LON0 + 0.01 < v[1] < LON1 - 0.01 and sea[cell(v[0], v[1])]}
tlast = bu.t.max(); ser = {}
for s in meta:
    g = bu[bu.station == s]; x = g.f.values; t = g.t.values
    sp = [i for i in range(1, len(x) - 1) if abs(x[i] - x[i - 1]) > 0.9 and abs(x[i] - x[i + 1]) > 0.9 and (x[i] - x[i - 1]) * (x[i] - x[i + 1]) > 0]
    keep = np.ones(len(x), bool); keep[sp] = False; ser[s] = (t[keep], x[keep])
def wmean(s, a, b):
    t, x = ser[s]; m_ = (t >= np.datetime64(a)) & (t < np.datetime64(b)); return float(x[m_].mean()) if m_.any() else np.nan
S = sorted(s for s in meta if not np.isnan(wmean(s, tlast - pd.Timedelta(hours=24), tlast + pd.Timedelta(minutes=1))))
print("buoys with fresh water temps:", [(s, meta[s][2]) for s in S])
BL = np.array([[meta[s][0], meta[s][1]] for s in S]); NB = len(S)
dkb = np.array([dmain[cell(*BL[i])] for i in range(NB)]); ub = np.array([U[cell(*BL[i])] for i in range(NB)])
near = dkb < 15.0
B24 = np.array([wmean(s, tlast - pd.Timedelta(hours=24), tlast + pd.Timedelta(minutes=1)) for s in S])
latest = {s: (pd.Timestamp(ser[s][0][-1]), float(ser[s][1][-1])) for s in S}
def k_an(u1, v1, u2, v2, Lu=12.0, Lv=3.0, sf=0.5): return sf ** 2 * np.exp(-0.5 * ((u1[:, None] - u2[None, :]) / Lu) ** 2 - 0.5 * ((v1[:, None] - v2[None, :]) / Lv) ** 2)
def k_iso(a1, o1, a2, o2, Ls=30.0, sf=0.4): return sf ** 2 * np.exp(-0.5 * (((a1[:, None] - a2[None, :]) * KY) ** 2 + ((o1[:, None] - o2[None, :]) * KX) ** 2) / Ls ** 2)
def corr(res, idx, qa, qo, qu, qv, nz=0.25):
    idx = np.array(idx); o = res[idx].mean(); r = res[idx] - o; out = o + 0 * qa
    n_ = idx[near[idx]]; f_ = idx[~near[idx]]
    if len(n_):
        K = k_an(ub[n_], dkb[n_], ub[n_], dkb[n_]) + np.eye(len(n_)) * nz ** 2; out = out + k_an(qu, qv, ub[n_], dkb[n_]) @ np.linalg.solve(K, r[np.isin(idx, n_)])
    if len(f_):
        K = k_iso(BL[f_, 0], BL[f_, 1], BL[f_, 0], BL[f_, 1]) + np.eye(len(f_)) * nz ** 2; out = out + k_iso(qa, qo, BL[f_, 0], BL[f_, 1]) @ np.linalg.solve(K, r[np.isin(idx, f_)])
    return out
# ---------- scorecards over every sharp day ----------
mk_of = lambda sd: days.index(next(t for t in days if t[:10] == sd[:10])) if any(t[:10] == sd[:10] for t in days) else None
res_by_w = {}; card = {"mur": [], "sharp": []}; perbuoy = {s: [] for s in S}
TDAYS, WS, WC = (days, (0.0,), 0.0) if BLEND_ONLY else (sdays, (1.0, 0.75, 0.5), 0.75)   # test days, mixes tried, the mix the scorecards use
for W in WS:
    E_, P_ = [], []
    for k, sd in enumerate(TDAYS):
        mk = mk_of(sd)
        if mk is None: continue
        day = pd.Timestamp(sd[:10]); yb = np.array([wmean(s, day, day + pd.Timedelta(days=1)) for s in S]); ok = ~np.isnan(yb)
        bgs, npx = (cube[mk], 0) if BLEND_ONLY else full(L[k], cube[mk]); bgx = W * bgs + (1 - W) * cube[mk]
        bgb = np.array([bil(bgx, *BL[i]) for i in range(NB)]); r = yb - bgb
        for i in np.nonzero(ok)[0]:
            idx = [j for j in np.nonzero(ok)[0] if j != i]
            e = bgb[i] + corr(r, idx, BL[[i], 0], BL[[i], 1], ub[[i]], dkb[[i]])[0] - yb[i]; E_.append(e)
            if W == WC: perbuoy[S[i]].append(e)
        if W == WC:
            card["mur"] += list((np.array([bil(cube[mk], *BL[i]) for i in range(NB)]) - yb)[ok])
            for i in ([] if BLEND_ONLY else np.nonzero(ok)[0]):
                fy, fx = (BL[i, 0] - la0) / R, (BL[i, 1] - lo0) / R; best_ = None
                for a in range(max(0, int(fy) - 2), min(ny, int(fy) + 3)):
                    for b in range(max(0, int(fx) - 2), min(nx, int(fx) + 3)):
                        if np.isnan(L[k, a, b]): continue
                        dd = math.hypot((la0 + a * R - BL[i, 0]) * KY, (lo0 + b * R - BL[i, 1]) * KX)
                        if best_ is None or dd < best_[0]: best_ = (dd, L[k, a, b])
                if best_ and best_[0] <= 3.0: card["sharp"].append(best_[1] - yb[i])
        if k < len(TDAYS) - 1:
            nd = pd.Timestamp(TDAYS[k + 1][:10]); yn = np.array([wmean(s, nd, nd + pd.Timedelta(days=1)) for s in S]); okn = ok & ~np.isnan(yn)
            P_ += list((bgb + np.nanmean(r) - yn)[okn])
    E_ = np.array(E_); P_ = np.array(P_)
    res_by_w[W] = {"loo": round(float(np.sqrt((E_ ** 2).mean())), 2), "looMax": round(float(np.abs(E_).max()), 2), "n": len(E_), "nextDay": round(float(np.sqrt((P_ ** 2).mean())), 2), "nextN": len(P_)}
    print("W", W, res_by_w[W])
Wb = min(res_by_w, key=lambda w: res_by_w[w]["loo"] + (0.005 if w != 0.75 else 0))
st = lambda e: {"n": len(e), "rms": round(float(np.sqrt(np.mean(np.square(e)))), 2), "mean": round(float(np.mean(e)), 2), "max": round(float(np.max(np.abs(e))), 2)} if len(e) else {"n": 0}
rep["W"] = Wb; rep["wtest"] = {str(k): v for k, v in res_by_w.items()}; rep["mur"] = st(card["mur"]); rep["sharp"] = st(card["sharp"])
rep["looBy"] = {s: round(float(np.sqrt(np.mean(np.square(v)))), 2) for s, v in perbuoy.items() if v}
rep["miss"] = {}
for i, s in enumerate(S):
    e = []
    for k, sd in enumerate(TDAYS):
        mk = mk_of(sd)
        if mk is None: continue
        day = pd.Timestamp(sd[:10]); y = wmean(s, day, day + pd.Timedelta(days=1))
        if not np.isnan(y): e.append(bil(cube[mk], *BL[i]) - y)
    rep["miss"][s] = round(float(np.sqrt(np.mean(np.square(e)))), 2) if e else None
# ---------- best guess now ----------
if BLEND_ONLY:   # the newest blend day alone (W 0)
    mkb = len(days) - 1; bg = cube[mkb].copy()
else:
    kb = len(sdays) - 1
    while rep["sharp_px"][sdays[kb][:10]] < 0.3 * max(rep["sharp_px"].values()): kb -= 1     # newest mostly-clear sharp day
    mkb = mk_of(sdays[kb])
    if mkb is None:   # blend not posted yet for the newest sharp day: use the newest blend day on or before it
        mkb = max([i for i, t in enumerate(days) if t[:10] <= sdays[kb][:10]] or [len(days) - 1])
    bg, npx = full(L[kb], cube[mkb])
    if not npx:   # nearly every day clouded out: this would be the blend alone under the sharp map's date (Dec 26, 2026). The site keeps its last chart
        raise SystemExit(f"NO CHART: the sharp map has under 30 clear pixels in the box on {sdays[kb][:10]}, the day this chart would be from")
bgw = Wb * bg + (1 - Wb) * cube[mkb]
bgb = np.array([bil(bgw, *BL[i]) for i in range(NB)]); r = B24 - bgb
cf = corr(r, list(range(NB)), LAT.ravel(), LON.ravel(), U.ravel(), dmain.ravel()).reshape(NY, NX)
bestF = bgw + cf
rep["best"] = {"fromSharp": None if BLEND_ONLY else sdays[kb][:10], "blendDay": days[mkb][:10], "buoyEnd": tlast.strftime("%Y-%m-%dT%H:%MZ"), "offset": round(float(r.mean()), 2), "resid": dict(zip(S, np.round(r, 2).tolist())),
               "atBuoy": dict(zip(S, np.round([bil(bestF, *BL[i]) - B24[i] for i in range(NB)], 2).tolist()))}
if BLEND_ONLY: rep["best"]["blendOnly"] = True
sw = {}
for s in S:
    t, x = ser[s]; g = pd.Series(x, index=pd.to_datetime(t)); g = g[g.index >= tlast - pd.Timedelta(hours=24)].resample("2h").mean().dropna(); sw[s] = round(float(g.max() - g.min()), 2)
rep["swing"] = sw
rep["buoys"] = {s: {"lat": meta[s][0], "lon": meta[s][1], "name": meta[s][2], "f24": round(float(B24[i]), 2), "latest_f": round(latest[s][1], 2), "latest_utc": latest[s][0].strftime("%Y-%m-%dT%H:%MZ"),
                    "dmain_km": round(float(dkb[i]), 1), "ds_nm": round(float(ds[cell(*BL[i])]), 1)} for i, s in enumerate(S)}
np.save("b_cube.npy", cube); np.save("b_L.npy", L); np.save("b_SC.npy", SC); np.save("b_bestF.npy", bestF); np.save("b_bg.npy", bg)
json.dump({"seen": seen_days, "days": [d[:10] for d in days], "sdays": [d[:10] for d in sdays], "grid": [la0, lo0, R, ny, nx]}, open("b_days.json", "w"))
json.dump(rep, open("b_model.json", "w"), indent=1, default=str)
print(json.dumps({k: rep[k] for k in ("W", "wtest", "mur", "sharp", "looBy", "best", "swing")}, indent=1, default=str))
for lo_, hi_ in ((0, 1.5), (1.5, 5), (5, 10), (10, 25), (25, 999)):
    mm = sea & (ds >= lo_) & (ds < hi_); print(f"{lo_}-{hi_} nm: {bestF[mm].mean():.2f} ({bestF[mm].min():.2f}-{bestF[mm].max():.2f})")
