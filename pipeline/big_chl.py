"""Chlorophyll for the big chart. Sentinel-3A/3B OLCI at 0.02 deg (in/m_S3A.csv, in/m_S3B.csv), with the 0.01-deg
inner-box files (in/olci_S3A.csv, in/olci_S3B.csv) used inside the Dana Point-Oceanside box for the same passes.
Outputs b_chl.json (page keys + text) and b_chl_*.npy"""
import json, math, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter, binary_dilation, uniform_filter, label, distance_transform_edt
from big_cfg import *
sea = np.load("b_sea.npy"); ds = np.load("b_ds.npy"); OFF = sea & (ds > 0.6); NSEA = int(sea.sum())
CT = math.log10(4 / 3)
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
lab = lambda s: f"{MON[int(s[5:7]) - 1]} {int(s[8:10])}"
rng = lambda a, b: lab(a) + "–" + (str(int(b[8:10])) if a[5:7] == b[5:7] else lab(b))
def load(f, sat):
    d = pd.read_csv(f, skiprows=[1]); d = d.rename(columns={"chlor_a": "c"}); d["sat"] = sat; d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); return d
big = pd.concat([load("in/m_S3A.csv", "S3A"), load("in/m_S3B.csv", "S3B")])
inner = pd.concat([load("in/olci_S3A.csv", "S3A"), load("in/olci_S3B.csv", "S3B")])
inner_keys = set(zip(inner.sat, inner.t))
I0, J0 = cell(INNER[1], INNER[0]); I1, J1 = cell(INNER[3], INNER[2]); inbox = np.zeros((NY, NX), bool); inbox[I0:I1 + 1, J0:J1 + 1] = True
def to_grid(g, maxd):
    """nearest source point within maxd degrees (each axis) of each 0.01 cell"""
    g = g[np.isfinite(g.c) & (g.c > 0.005) & (g.c < 60)]
    A = np.full((NY, NX), np.nan)
    if not len(g): return A
    la = g.latitude.values; lo = g.longitude.values; v = np.log10(g.c.values); I, J, DD, VV = [], [], [], []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            i = np.rint((la - LAT0) / RES).astype(int) + di; j = np.rint((lo - LON0) / RES).astype(int) + dj
            ok = (i >= 0) & (i < NY) & (j >= 0) & (j < NX)
            dd = np.maximum(np.abs(LAT0 + i * RES - la), np.abs(LON0 + j * RES - lo)); ok &= dd <= maxd
            I.append(i[ok]); J.append(j[ok]); DD.append(dd[ok]); VV.append(v[ok])
    I, J, DD, VV = map(np.concatenate, (I, J, DD, VV)); o = np.argsort(-DD, kind="stable")
    A[I[o], J[o]] = VV[o]                       # nearest point is written last and wins
    return A
rep = {"passes": []}; passes = []
for (sat, t), g in big.groupby(["sat", "t"]):
    A = to_grid(g, 0.0101)
    if (sat, t) in inner_keys:
        Ai = to_grid(inner[(inner.sat == sat) & (inner.t == t)], 0.0051); A[inbox] = Ai[inbox]
    A[~sea] = np.nan
    B = A.copy(); drop = 0
    for a, b in zip(*np.nonzero(~np.isnan(A))):
        nb = A[max(0, a - 1):a + 2, max(0, b - 1):b + 2].ravel(); nb = nb[~np.isnan(nb)]
        if len(nb) >= 4 and abs(A[a, b] - np.median(nb)) > 0.5: B[a, b] = np.nan; drop += 1
    cloud = sea & np.isnan(B) & (ds > 1.0); lb, nl = label(cloud)
    if nl: cloud = np.isin(lb, 1 + np.nonzero(np.bincount(lb.ravel())[1:] >= 6)[0])
    B[binary_dilation(cloud, iterations=1) & ~cloud] = np.nan
    cov = float((~np.isnan(B) & sea).sum() / NSEA); pst = t - pd.Timedelta(hours=8)
    passes.append({"sat": sat, "t": t, "date": pst.strftime("%Y-%m-%d"), "cov": cov, "A": B})
    rep["passes"].append({"sat": sat, "utc": t.strftime("%Y-%m-%d %H:%M"), "pst": pst.strftime("%a %b %d %I:%M %p"), "cover": round(cov * 100), "speckle": drop,
                          "median": None if cov == 0 else round(float(10 ** np.nanmedian(B[sea])), 3), "hires_inside": (sat, t) in inner_keys})
for p in rep["passes"]: print(p)
day = {}
for d_ in sorted(set(p["date"] for p in passes)):
    S_ = [p["A"] for p in passes if p["date"] == d_ and p["cov"] > 0]
    if not S_: continue
    m = np.nanmean(np.array(S_), axis=0) if len(S_) > 1 else S_[0]
    day[d_] = {"A": m, "sats": sorted(set(p["sat"] for p in passes if p["date"] == d_ and p["cov"] > 0)), "cov": float((~np.isnan(m) & sea).sum() / NSEA)}
keep = [k for k in sorted(day) if day[k]["cov"] >= 0.10][-7:]
print("days kept:", [(k, round(day[k]["cov"] * 100)) for k in keep])
def nsmooth(A, s):
    m = ~np.isnan(A); num = gaussian_filter(np.where(m, A, 0.0), s); den = gaussian_filter(m.astype(float), s); return np.where(m, num / np.maximum(den, 1e-9), np.nan)
def cgrad(A):
    S_ = nsmooth(A, 1.0); fullm = uniform_filter((~np.isnan(A)).astype(float), 3) > 0.999
    gy, gx = np.gradient(np.where(np.isnan(S_), 0, S_), RES * KY / 1.852, RES * KX / 1.852); return np.where(fullm & OFF, np.hypot(gx, gy), np.nan)
comp = np.full((NY, NX), np.nan); age = np.full((NY, NX), -1)
for n, k in enumerate(keep):
    A = nsmooth(day[k]["A"], 0.7); m = ~np.isnan(A); comp[m] = A[m]; age[m] = n
comp[~sea] = np.nan; age[~sea] = -1
seam = np.zeros((NY, NX), bool)
for di in (-1, 0, 1):
    for dj in (-1, 0, 1):
        sh = np.full((NY, NX), -1); sh[max(0, di):NY + min(0, di), max(0, dj):NX + min(0, dj)] = age[max(0, -di):NY - max(0, di), max(0, -dj):NX - max(0, dj)]
        seam |= (sh >= 0) & (age >= 0) & (sh != age)
maps = [nsmooth(day[k]["A"], 0.7) for k in keep] + [comp]
shares = {keep[n]: round(100 * float((age == n).sum() / max(1, (age >= 0).sum()))) for n in range(len(keep))}
main = max(shares, key=shares.get); newest = keep[-1]
labs = [lab(k) for k in keep] + [f"newest clear look (mostly {lab(main)})"]
short = [lab(k) for k in keep] + [f"mostly {lab(main)}"]
ticks = [str(int(k[8:10])) for k in keep] + ["new"]
covs = [day[k]["cov"] for k in keep] + [float((~np.isnan(comp) & sea).sum() / NSEA)]
notes = [f"{' and '.join('Sentinel-' + s[1:] for s in day[k]['sats'])} pass{'es' if len(day[k]['sats']) > 1 else ''}, mid-morning; {round(day[k]['cov'] * 100)}% of the water clear of cloud." for k in keep]
notes.append("Each spot shows its newest clear reading: " + ", ".join(f"{lab(k)} {shares[k]}%" for k in keep if shares[k] > 0) + ".")
def contour(field, level, km):
    fig, ax = plt.subplots(); cs = ax.contour(lons, lats, field, levels=[level]); out = []
    for s in cs.allsegs[0]:
        if len(s) < 4: continue
        if np.hypot(np.diff(s[:, 0]) * KX, np.diff(s[:, 1]) * KY).sum() >= km: out.append([[round(float(x), 4), round(float(y), 4)] for x, y in s])
    plt.close(fig); return out
G = [cgrad(M) for M in maps]; G[-1] = np.where(seam, np.nan, G[-1])
cbrk = [contour(np.nan_to_num(g), CT, 2.5) for g in G]
cb = np.nan_to_num(G[-1]) >= CT
best = np.load("b_bestF.npy"); bm = np.where(sea, best, np.nan)
idx = distance_transform_edt(np.isnan(bm), return_distances=False, return_indices=True); bs = gaussian_filter(bm[idx[0], idx[1]], 1.0)
gy, gx = np.gradient(bs, RES * KY / 1.852, RES * KX / 1.852); tb = (np.hypot(gx, gy) >= 0.22) & OFF
core = tb & cb & OFF; edge = binary_dilation(core, iterations=1) & OFF
cedge = contour(edge.astype(float), 0.5, 4.0)
vals = np.concatenate([M[sea & ~np.isnan(M)] for M in maps])
crange = [math.floor(np.percentile(vals, 2) * 20) / 20, math.ceil(np.percentile(vals, 98) * 20) / 20]
C = 10 ** comp; blue = (C < 0.2) & sea; green = (C >= 1) & sea; clear = ~np.isnan(C) & sea
noise = []
for a, b in zip(keep[:-1], keep[1:]):
    A1, A2 = nsmooth(day[a]["A"], 0.7), nsmooth(day[b]["A"], 0.7); m = ~np.isnan(A1) & ~np.isnan(A2) & OFF
    if m.sum() > 50: noise.append(float(np.median(np.abs(A2[m] - A1[m]))))
P = rep["passes"]; dates = sorted(p["utc"][:10] for p in P)
def at(la, lo):
    v = C[cell(la, lo)]; return None if np.isnan(v) else float(v)
cls = lambda c: "clear blue" if c < 0.15 else "blue-green" if c < 0.3 else "green" if c < 1 else "off-color green"
box = at(33.2795, -117.5747)
cstats = {"stamp": f"Sentinel-3 OLCI, newest clear look mostly {lab(main)}" + (f", latest patches {lab(newest)}" if newest != main else ""),
          "range": rng(keep[0], keep[-1]),
          "what": "Copernicus Sentinel-3A and 3B OLCI chlorophyll: 300 m pixels sampled every 2 km chart-wide and every 1 km between Laguna and Leucadia; mid-morning passes",
          "check": "Cloud on each pass; each pixel vs its neighbors; pixels touching cloud dropped; the same spot from one clear day to the next",
          "result": (f"{len(P)} passes {rng(dates[0], dates[-1])}: {len(keep)} were at least 10% clear ({', '.join(lab(k) for k in keep)}). "
                     f"Dropped {sum(p['speckle'] for p in P)} pixels more than 3 times off their neighbors. "
                     + (f"Between clear days the same spot typically changed by a factor of {10 ** float(np.median(noise)):.2f}. " if noise else "")
                     + "No buoy here measures chlorophyll, so there is nothing to score it against")}
clede = (f"Water color is older than the temps: the newest clear satellite look is mostly {lab(main)}"
         + (f" (patches to {lab(newest)})" if newest != main else "") + f". Clear water under 0.2 mg/m³ covered {round(100 * blue.sum() / max(1, clear.sum()))}% of the clear water"
         + (", with green water along the beach" if green.any() else "") + (f"; Box Canyon sat in {cls(box)} water ({box:.2f})." if box else "."))
out = {"cdays": keep + ["comp"], "clabs": labs, "cshort": short, "cticks": ticks, "cnotes": notes, "crange": crange,
       "ccube": maps, "cbrk": cbrk, "cedge": cedge, "cbrkCell": cb, "cedgeCell": edge, "cage": age, "cagedays": [lab(k) for k in keep], "cstats": cstats, "clede": clede}
np.save("b_chl_comp.npy", comp)
import pickle; pickle.dump(out, open("b_chl.pkl", "wb"))
print(json.dumps({"shares": shares, "core": int(core.sum()), "edge": int(edge.sum()), "cbrk_lines": [len(c) for c in cbrk], "crange_mg": [round(10 ** x, 3) for x in crange],
                  "blue_pct": round(100 * blue.sum() / max(1, clear.sum())), "box": box}, indent=1)); print(cstats); print(clede)
