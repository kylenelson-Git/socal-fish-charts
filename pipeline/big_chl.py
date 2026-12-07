"""Chlorophyll for the big chart. Sentinel-3A/3B OLCI at 0.02 deg (in/m_S3A.csv, in/m_S3B.csv), with the 0.01-deg
inner-box files (in/olci_S3A.csv, in/olci_S3B.csv) used inside the Dana Point-Oceanside box for the same passes.
Where Sentinel-3 saw cloud, NOAA-20/21 VIIRS (in/v_N20.csv, in/v_N21.csv; early afternoon) fill in, shifted to Sentinel-3's
level; a hidden-look test each run drops them if they make the map worse.
Outputs b_chl.json (page keys + text) and b_chl_*.npy"""
import warnings
import json, math, os, numpy as np, pandas as pd, matplotlib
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
def clean(A):
    """speckles (a pixel more than 3 times off the median of its neighbors), then every pixel touching a cloud"""
    A[~sea] = np.nan
    B = A.copy(); drop = 0
    for a, b in zip(*np.nonzero(~np.isnan(A))):
        nb = A[max(0, a - 1):a + 2, max(0, b - 1):b + 2].ravel(); nb = nb[~np.isnan(nb)]
        if len(nb) >= 4 and abs(A[a, b] - np.median(nb)) > 0.5: B[a, b] = np.nan; drop += 1
    cloud = sea & np.isnan(B) & (ds > 1.0); lb, nl = label(cloud)
    if nl: cloud = np.isin(lb, 1 + np.nonzero(np.bincount(lb.ravel())[1:] >= 6)[0])
    B[binary_dilation(cloud, iterations=1) & ~cloud] = np.nan
    return B, drop
rep = {"passes": []}; passes = []
def add_pass(sat, t, A):
    B, drop = clean(A)
    cov = float((~np.isnan(B) & sea).sum() / NSEA); pst = t - pd.Timedelta(hours=8)
    passes.append({"sat": sat, "t": t, "date": pst.strftime("%Y-%m-%d"), "cov": cov, "A": B})
    rep["passes"].append({"sat": sat, "utc": t.strftime("%Y-%m-%d %H:%M"), "pst": pst.strftime("%a %b %d %I:%M %p"), "cover": round(cov * 100), "speckle": drop,
                          "median": None if cov == 0 else round(float(10 ** np.nanmedian(B[sea])), 3), "hires_inside": (sat, t) in inner_keys})
for (sat, t), g in big.groupby(["sat", "t"]):
    A = to_grid(g, 0.0101)
    if (sat, t) in inner_keys:
        Ai = to_grid(inner[(inner.sat == sat) & (inner.t == t)], 0.0051); A[inbox] = Ai[inbox]
    add_pass(sat, t, A)
# NOAA-20/21 VIIRS (fetch.py, optional): early afternoon, after the morning marine layer has often burned off. Sampled every
# 0.0225 deg, so each point reaches 0.0114 deg. Their times are the middle of NOAA's U.S.-wide composite (~11:30 AM PST);
# the pass over this chart is ~1:30 PM the same day.
VIIRS = [s_ for s_ in ("N20", "N21") if os.path.exists(f"in/v_{s_}.csv")]
for s_ in VIIRS:
    for t, g in load(f"in/v_{s_}.csv", s_).groupby("t"): add_pass(s_, t, to_grid(g, 0.0114))
for p in rep["passes"]: print(p)
def mean_of(S_):
    if len(S_) == 1: return S_[0]
    with np.errstate(all="ignore"), warnings.catch_warnings():   # a cell no pass saw clear is NaN, quietly
        warnings.simplefilter("ignore", RuntimeWarning); return np.nanmean(np.array(S_), axis=0)
olci_d, viirs_d = {}, {s_: {} for s_ in VIIRS}
for d_ in sorted(set(p["date"] for p in passes)):
    S_ = [p["A"] for p in passes if p["date"] == d_ and p["sat"] in ("S3A", "S3B") and p["cov"] > 0]
    if S_: olci_d[d_] = mean_of(S_)
    for s_ in VIIRS:
        S_ = [p["A"] for p in passes if p["date"] == d_ and p["sat"] == s_ and p["cov"] > 0]
        if S_: viirs_d[s_][d_] = mean_of(S_)
# Level match: each VIIRS satellite reads chlorophyll a bit differently from Sentinel-3 (other sensor, other recipe), so it is
# shifted to Sentinel-3's level by the median difference on spots both saw clear the same day. When they shared too few clear
# spots in this run's 16 days, the shift measured Nov 16-Dec 2, 2026 stands in (Sentinel-3 / VIIRS: 0.90 NOAA-20, 0.67 NOAA-21).
DEFAULT_OFF = {"N20": -0.046, "N21": -0.174}
match = {}
for s_ in VIIRS:
    dif = {}
    for d_, V_ in viirs_d[s_].items():
        if d_ not in olci_d: continue
        m_ = sea & ~np.isnan(olci_d[d_]) & ~np.isnan(V_)
        if m_.sum() >= 50: dif[d_] = (olci_d[d_] - V_)[m_]
    n_ = sum(len(x) for x in dif.values())
    if n_ >= 300:
        allx = np.concatenate(list(dif.values())); off = float(np.median(allx))
        match[s_] = {"off": off, "spread": float(np.median(np.abs(allx - off))), "n": n_, "days": len(dif), "measured": True}
    else: match[s_] = {"off": DEFAULT_OFF[s_], "spread": None, "n": n_, "days": len(dif), "measured": False}
    match[s_]["dif"] = dif
    if abs(match[s_]["off"]) > 0.5: print(f"VIIRS {s_}: shift {match[s_]['off']:+.2f} is too large to trust; left out"); del match[s_]
def lodo(s_, skip):
    """the shift without day `skip` (so the hidden-look test never grades a day with a shift fitted on it)"""
    m_ = match[s_]; rest = [x for d_, x in m_["dif"].items() if d_ != skip]
    return float(np.median(np.concatenate(rest))) if m_["measured"] and sum(len(x) for x in rest) >= 300 else m_["off"]
def vday(d_, offs):
    S_ = [viirs_d[s_][d_] + o_ for s_, o_ in offs.items() if d_ in viirs_d[s_]]
    return mean_of(S_) if S_ else None
def merged(d_, offs):
    """Sentinel-3 where it saw the water that day; VIIRS (matched) only where Sentinel-3 didn't"""
    O_, V_ = olci_d.get(d_), (vday(d_, offs) if offs else None)
    if O_ is None or V_ is None: return O_ if V_ is None else V_
    return np.where(np.isnan(O_), V_, O_)
alld = sorted(set(olci_d) | {d_ for s_ in match for d_ in viirs_d[s_]})
# Hidden-look test, like the hidden-buoy test for the temps: hide each clear Sentinel-3 day and rebuild the map "as of" that
# day from everything else up to it (each spot's newest clear look over the previous 10 days), with and without VIIRS. Graded
# against the hidden day on the spots the Sentinel-3-only map covers, in log10 units (0.1 = a factor of 1.26).
ht = {"days": 0, "better": 0, "worse": 0, "e0": [], "e1": [], "new": 0}
if match:
    for D_ in sorted(olci_d):
        truth = olci_d[D_]; tm = ~np.isnan(truth) & sea
        if tm.sum() < 300: continue
        offs = {s_: lodo(s_, D_) for s_ in match}
        base = np.full((NY, NX), np.nan); withv = np.full((NY, NX), np.nan)
        for e_ in [x for x in alld if x < D_][-10:]:
            if e_ in olci_d: w_ = ~np.isnan(olci_d[e_]); base[w_] = olci_d[e_][w_]
            M_ = merged(e_, offs)
            if M_ is not None: w_ = ~np.isnan(M_); withv[w_] = M_[w_]
        V0 = vday(D_, offs)
        if V0 is not None: w_ = ~np.isnan(V0); withv[w_] = V0[w_]
        same = tm & ~np.isnan(base)
        if same.sum() < 100: continue
        e0 = np.abs(base - truth)[same]; e1 = np.abs(withv - truth)[same]
        ht["days"] += 1; ht["better"] += int(e1.mean() < e0.mean() - 1e-4); ht["worse"] += int(e1.mean() > e0.mean() + 1e-4)
        ht["e0"].append(e0); ht["e1"].append(e1); ht["new"] += int((tm & np.isnan(base) & ~np.isnan(withv)).sum())
if ht["days"]:
    E0, E1 = np.concatenate(ht["e0"]), np.concatenate(ht["e1"])
    ht.update(m0=float(E0.mean()), m1=float(E1.mean()), x0=float(10 ** np.median(E0)), x1=float(10 ** np.median(E1)))
# VIIRS stays unless the test shows it making the map more than 5% worse (a sensor or processing fault would show up here);
# with fewer than 3 days to test, it stays on the strength of the Nov-Dec 2026 test (closer on 7 of 11 hidden days, worse on 1).
use_viirs = bool(match) and (ht["days"] < 3 or ht["m1"] <= ht["m0"] * 1.05)
offs = {s_: match[s_]["off"] for s_ in match} if use_viirs else {}
rep["viirs"] = {"files": VIIRS, "used": use_viirs, "match": {s_: {k: v for k, v in m_.items() if k != "dif"} for s_, m_ in match.items()},
                "test": {k: v for k, v in ht.items() if k not in ("e0", "e1")}}
print("VIIRS:", rep["viirs"])
day = {}
for d_ in alld:
    O_ = olci_d.get(d_); M_ = merged(d_, offs)
    if M_ is None: continue
    src = np.where(np.isnan(M_), -1, 1)
    if O_ is not None: src[~np.isnan(O_)] = 0
    used = sorted(set(p["sat"] for p in passes if p["date"] == d_ and p["cov"] > 0 and (p["sat"] in ("S3A", "S3B") or p["sat"] in offs)))
    day[d_] = {"A": M_, "src": src, "sats": used, "cov": float((~np.isnan(M_) & sea).sum() / NSEA),
               "covO": 0.0 if O_ is None else float((~np.isnan(O_) & sea).sum() / NSEA)}
keep = [k for k in sorted(day) if day[k]["cov"] >= 0.10][-7:]
print("days kept:", [(k, round(day[k]["cov"] * 100), round(day[k]["covO"] * 100)) for k in keep])
PM = use_viirs and any(day[k]["cov"] - day[k]["covO"] >= 0.005 for k in keep)   # afternoon looks are in the map
def nsmooth(A, s):
    m = ~np.isnan(A); num = gaussian_filter(np.where(m, A, 0.0), s); den = gaussian_filter(m.astype(float), s); return np.where(m, num / np.maximum(den, 1e-9), np.nan)
def cgrad(A):
    S_ = nsmooth(A, 1.0); fullm = uniform_filter((~np.isnan(A)).astype(float), 3) > 0.999
    gy, gx = np.gradient(np.where(np.isnan(S_), 0, S_), RES * KY / 1.852, RES * KX / 1.852); return np.where(fullm & OFF, np.hypot(gx, gy), np.nan)
comp = np.full((NY, NX), np.nan); age = np.full((NY, NX), -1); csrc = np.full((NY, NX), -1)
for n, k in enumerate(keep):
    A = nsmooth(day[k]["A"], 0.7); m = ~np.isnan(A); comp[m] = A[m]; age[m] = n; csrc[m] = day[k]["src"][m]
comp[~sea] = np.nan; age[~sea] = -1; csrc[~sea] = -1
def seams(key):
    """cells next to a cell from another look (another day, or Sentinel-3 beside VIIRS): a step there is a seam, not a front"""
    out_ = np.zeros((NY, NX), bool)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            sh = np.full((NY, NX), -1); sh[max(0, di):NY + min(0, di), max(0, dj):NX + min(0, dj)] = key[max(0, -di):NY - max(0, di), max(0, -dj):NX - max(0, dj)]
            out_ |= (sh >= 0) & (key >= 0) & (sh != key)
    return out_
seam = seams(np.where(age >= 0, age * 2 + np.maximum(csrc, 0), -1))
maps = [nsmooth(day[k]["A"], 0.7) for k in keep] + [comp]
shares = {keep[n]: round(100 * float((age == n).sum() / max(1, (age >= 0).sum()))) for n in range(len(keep))}
main = max(shares, key=shares.get); newest = keep[-1]
labs = [lab(k) for k in keep] + [f"newest clear look (mostly {lab(main)})"]
short = [lab(k) for k in keep] + [f"mostly {lab(main)}"]
ticks = [str(int(k[8:10])) for k in keep] + ["new"]
covs = [day[k]["cov"] for k in keep] + [float((~np.isnan(comp) & sea).sum() / NSEA)]
def note(k):
    o = [s for s in day[k]["sats"] if s.startswith("S3")]; v = [s for s in day[k]["sats"] if s.startswith("N")]
    add, clr = day[k]["cov"] - day[k]["covO"], f"{round(day[k]['cov'] * 100)}% of the water clear of cloud."
    po = f"{' and '.join('Sentinel-' + s[1:] for s in o)} pass{'es' if len(o) > 1 else ''}, mid-morning"
    pv = f"{' and '.join('NOAA-' + s[1:] for s in v)} early afternoon"
    if o and v and add >= 0.005: return f"{po}, with {pv} filling in {round(add * 100)}% more; {clr}"
    if o: return f"{po}; {clr}"
    return f"{pv} only (no clear morning look); {clr}"
notes = [note(k) for k in keep]
notes.append("Each spot shows its newest clear reading: " + ", ".join(f"{lab(k)} {shares[k]}%" for k in keep if shares[k] > 0) + ".")
def contour(field, level, km):
    fig, ax = plt.subplots(); cs = ax.contour(lons, lats, field, levels=[level]); out = []
    for s in cs.allsegs[0]:
        if len(s) < 4: continue
        if np.hypot(np.diff(s[:, 0]) * KX, np.diff(s[:, 1]) * KY).sum() >= km: out.append([[round(float(x), 4), round(float(y), 4)] for x, y in s])
    plt.close(fig); return out
G = [cgrad(M) for M in maps]; G[-1] = np.where(seam, np.nan, G[-1])
for n, k in enumerate(keep): G[n] = np.where(seams(day[k]["src"]), np.nan, G[n])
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
nO = sum(1 for p in P if p["sat"] in ("S3A", "S3B")); nV = len(P) - nO
vtxt = ""
if match:
    vtxt = "VIIRS: " + "; ".join(
        f"NOAA-{s_[1:]} " + (f"read {10 ** -m_['off']:.2f} times Sentinel-3's level on {m_['n']:,} spots both saw clear the same day ({m_['days']} days), "
                             f"and once matched the two typically agree within a factor of {10 ** m_['spread']:.2f}" if m_["measured"] else
                             f"shared only {m_['n']} clear spots with Sentinel-3, so its usual level ({10 ** -m_['off']:.2f} times Sentinel-3) was used")
        for s_, m_ in match.items()) + ". "
    if ht["days"]: vtxt += (f"Hidden-look test (hide each clear Sentinel-3 day and rebuild the map from the other looks, {ht['days']} days): typical miss a factor of "
                            f"{ht['x1']:.2f} with VIIRS vs {ht['x0']:.2f} without; closer on {ht['better']} days, further on {ht['worse']}"
                            + ("" if use_viirs else ", so VIIRS was left out this run") + ". ")
cstats = {"stamp": f"Sentinel-3 OLCI{' + NOAA-20/21 VIIRS' if PM else ''}, newest clear look mostly {lab(main)}" + (f", latest patches {lab(newest)}" if newest != main else ""),
          "range": rng(keep[0], keep[-1]),
          "what": ("Copernicus Sentinel-3A and 3B OLCI chlorophyll: 300 m pixels sampled every 2 km chart-wide and every 1 km between Laguna and Leucadia; mid-morning passes"
                   + ("; where those were cloudy, NOAA-20 and NOAA-21 VIIRS (750 m pixels sampled every 2 km, early afternoon) shifted to Sentinel-3's level" if PM else "")),
          "check": ("Cloud on each pass; each pixel vs its neighbors; pixels touching cloud dropped; the same spot from one clear day to the next"
                    + ("; VIIRS matched to Sentinel-3 on spots both saw clear the same day, and dropped if a hidden-look test says it makes the map worse" if match else "")),
          "result": (f"{nO} Sentinel-3 passes" + (f" and {nV} VIIRS passes" if nV else "") + f" {rng(dates[0], dates[-1])}: {len(keep)} days were at least 10% clear ({', '.join(lab(k) for k in keep)}). "
                     f"Dropped {sum(p['speckle'] for p in P)} pixels more than 3 times off their neighbors. "
                     + (f"Between clear days the same spot typically changed by a factor of {10 ** float(np.median(noise)):.2f}. " if noise else "")
                     + vtxt + ("No buoy here measures chlorophyll, so Sentinel-3 itself is the yardstick" if ht["days"] else "No buoy here measures chlorophyll, so there is nothing to score it against"))}
clede = (f"Water color is older than the temps: the newest clear satellite look is mostly {lab(main)}"
         + (f" (patches to {lab(newest)})" if newest != main else "") + f". Clear water under 0.2 mg/m³ covered {round(100 * blue.sum() / max(1, clear.sum()))}% of the clear water"
         + (", with green water along the beach" if green.any() else "") + (f"; Box Canyon sat in {cls(box)} water ({box:.2f})." if box else "."))
out = {"cdays": keep + ["comp"], "clabs": labs, "cshort": short, "cticks": ticks, "cnotes": notes, "crange": crange,
       "ccube": maps, "cbrk": cbrk, "cedge": cedge, "cbrkCell": cb, "cedgeCell": edge, "cage": age, "cagedays": [lab(k) for k in keep], "cstats": cstats, "clede": clede,
       "cpm": bool(PM)}   # afternoon (VIIRS) looks are in the map
np.save("b_chl_comp.npy", comp)
import pickle; pickle.dump(out, open("b_chl.pkl", "wb"))
print(json.dumps({"viirs_used": use_viirs, "afternoon_in_map": bool(PM), "shares": shares, "core": int(core.sum()), "edge": int(edge.sum()), "cbrk_lines": [len(c) for c in cbrk], "crange_mg": [round(10 ** x, 3) for x in crange],
                  "blue_pct": round(100 * blue.sum() / max(1, clear.sum())), "box": box}, indent=1)); print(cstats); print(clede)
