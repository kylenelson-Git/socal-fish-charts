"""Chlorophyll for the big chart. Sentinel-3A/3B OLCI at 0.02 deg (in/m_S3A.csv, in/m_S3B.csv), with the 0.01-deg
inner-box files (in/olci_S3A.csv, in/olci_S3B.csv) used inside the Dana Point-Oceanside box for the same passes.
Where Sentinel-3 saw cloud, the afternoon satellites fill in: NOAA-20/21 VIIRS (in/v_N20.csv, in/v_N21.csv; early afternoon)
and, since v0.18.1, NASA's Aqua MODIS (in/v_AQ.csv), each shifted to Sentinel-3's level; a hidden-look test each run drops
any of them that makes the map worse. NASA's PACE OCI (in/pace/v_PC.csv, pace.py) joins them only when SFC_PACE=1.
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
    d = pd.read_csv(f, skiprows=[1]); d = d.rename(columns={"chlor_a": "c", "chlorophyll": "c"})   # Aqua MODIS calls it chlorophyll
    if len(d) and d.longitude.max() > 180: d["longitude"] = d.longitude - 360                          # and runs 0-360
    d["sat"] = sat; d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); return d
# in/CHL_OK says "NOAA-21" when Sentinel-3 has no copy young enough (fetch.py, Dec 23, 2026): the map is then NOAA-21 alone, on its usual
# match to Sentinel-3 (DEFAULT_FIT), every day marked "estimated calibration". No Sentinel-3 file is read, not even one that is there.
ALONE = os.path.exists("in/CHL_OK") and open("in/CHL_OK").read().strip() == "NOAA-21"
NONE = pd.DataFrame({"sat": pd.Series(dtype=str), "t": pd.Series(dtype="datetime64[ns]"), **{k: pd.Series(dtype=float) for k in ("latitude", "longitude", "c")}})
big = NONE if ALONE else pd.concat([load("in/m_S3A.csv", "S3A"), load("in/m_S3B.csv", "S3B")])
import s3join   # sector CI (the west strip, optional): one field per satellite and day, DI wins on overlap
if not ALONE: big = s3join.merge_ci(big, [("in/m_S3A_CI.csv", "S3A"), ("in/m_S3B_CI.csv", "S3B")])   # a CI file that won't read is dropped alone
inner = NONE if ALONE else pd.concat([load("in/olci_S3A.csv", "S3A"), load("in/olci_S3B.csv", "S3B")])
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
def clean(A, east=None):
    """speckles (a pixel more than 3 times off the median of its neighbors), then every pixel touching a cloud"""
    A[~sea] = np.nan
    B = A.copy(); drop = 0
    for a, b in zip(*np.nonzero(~np.isnan(A))):
        nb = A[max(0, a - 1):a + 2, max(0, b - 1):b + 2].ravel(); nb = nb[~np.isnan(nb)]
        if len(nb) >= 4 and abs(A[a, b] - np.median(nb)) > 0.5: B[a, b] = np.nan; drop += 1
    cloud = sea & np.isnan(B) & (ds > 1.0); lb, nl = label(cloud)
    if nl: cloud = np.isin(lb, 1 + np.nonzero(np.bincount(lb.ravel())[1:] >= 6)[0])
    if east is not None: cloud[:, cell(LAT0, east)[1] + 2:] = False   # a CI-only pass: east of its own data is outside it, not cloud
    B[binary_dilation(cloud, iterations=1) & ~cloud] = np.nan
    return B, drop
rep = {"passes": []}; passes = []
def add_pass(sat, t, A, east=None):
    B, drop = clean(A, east)
    cov = float((~np.isnan(B) & sea).sum() / NSEA); pst = t - pd.Timedelta(hours=8)
    passes.append({"sat": sat, "t": t, "date": pst.strftime("%Y-%m-%d"), "cov": cov, "A": B})
    rep["passes"].append({"sat": sat, "utc": t.strftime("%Y-%m-%d %H:%M"), "pst": pst.strftime("%a %b %d %I:%M %p"), "cover": round(cov * 100), "speckle": drop,
                          "median": None if cov == 0 else round(float(10 ** np.nanmedian(B[sea])), 3), "hires_inside": (sat, t) in inner_keys})
for (sat, t), g in big.groupby(["sat", "t"]):
    A = to_grid(g, 0.0101)
    if (sat, t) in inner_keys:
        Ai = to_grid(inner[(inner.sat == sat) & (inner.t == t)], 0.0051); A[inbox] = Ai[inbox]
    add_pass(sat, t, A, s3join.strip_east(g))
# The afternoon gap fillers (fetch.py, all optional), after the morning marine layer has often burned off:
#  - NOAA-20/21 VIIRS: sampled every 0.0225 deg, so each point reaches 0.0114 deg. Their times are the middle of NOAA's
#    U.S.-wide composite (~11:30 AM PST); the pass over this chart is ~1:30 PM the same day.
#  - NASA's Aqua MODIS (v0.18.1, NOAA CoastWatch's West Coast node): one map a day stamped noon UTC, the pass here in the
#    afternoon; sampled every 0.025 deg, so each point reaches 0.0126 deg. Added when NOAA's VIIRS chlorophyll stalled on
#    Dec 2, 2026 while Aqua kept posting.
FILL = {"N20": 0.0114, "N21": 0.0114, "AQ": 0.0126}
NAME = {"N20": "NOAA-20", "N21": "NOAA-21", "AQ": "Aqua MODIS"}
SRC = {s_: f"in/v_{s_}.csv" for s_ in FILL}
#  - NASA's PACE OCI (Dec 12, 2026; pace.py): about 1 km, averaged onto the VIIRS filler's 0.0225-deg lattice; passes around
#    11:40 AM-1:30 PM Pacific. OFF unless SFC_PACE=1: with the switch off its file is never read and nothing here changes.
if ALONE: FILL = {"N21": FILL["N21"]}   # the one whose match and hidden-look tests have held up
PACE_ON = os.environ.get("SFC_PACE") == "1" and not ALONE
if PACE_ON: FILL["PC"] = 0.0114; NAME["PC"] = "PACE OCI"; SRC["PC"] = "in/pace/v_PC.csv"
VIIRS = [s_ for s_ in FILL if os.path.exists(SRC[s_])]   # (named when they were all VIIRS; Aqua joined in v0.18.1, PACE in v0.27)
if PACE_ON: S3_NEWEST = max(p["t"] for p in passes)   # PACE passes more than 7 days older than the newest Sentinel-3 pass are not used (pace.FILL_MAX_D)
for s_ in VIIRS:
    for t, g in load(SRC[s_], s_).groupby("t"):
        if s_ == "PC" and t < S3_NEWEST - pd.Timedelta(days=7): continue
        add_pass(s_, t, to_grid(g, FILL[s_]))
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
# Level match: each afternoon satellite reads chlorophyll differently from Sentinel-3 (other sensor, other recipe), so it is
# matched to Sentinel-3's level on spots both saw clear the same day. VIIRS gets a plain shift (the median difference). Aqua
# MODIS gets a line: it reads relatively higher the greener the water (about 1.2 times Sentinel-3 in blue water, 2.5 times in
# green, Nov 21-Dec 6, 2026), so a single shift left it worse on every hidden day, while a line (log Sentinel-3 = a + b log
# Aqua) brought its typical miss down to VIIRS's. When they shared too few clear spots in this run's 16 days, the match
# measured in Nov-Dec 2026 stands in (Sentinel-3 / VIIRS: 0.90 NOAA-20, 0.67 NOAA-21, Nov 16-Dec 2; Aqua: the line below).
DEFAULT_FIT = {"N20": (-0.046, 1.0), "N21": (-0.174, 1.0), "AQ": (-0.486, 0.600)}
if PACE_ON: DEFAULT_FIT["PC"] = (-0.10, 1.0)   # PACE: a shift, the median of nine clear days (Dec 18-28, 2026: -0.20 to -0.07) against the map of that same day (README, "NASA PACE water color")
LINEAR = {"AQ"}
def fit(s_, pairs):
    """(a, b, spread) for Sentinel-3 ~ a + b * this satellite, in log10 units, from (satellite, Sentinel-3) pairs"""
    x = np.concatenate([p_[0] for p_ in pairs]); y = np.concatenate([p_[1] for p_ in pairs])
    if s_ in LINEAR: b, a = np.polyfit(x, y, 1)
    else: b, a = 1.0, np.median(y - x)
    return float(a), float(b), float(np.median(np.abs(y - (a + b * x))))
# The choice (big_cfg.choose_match, Dec 15, 2026): the measured match when there are enough shared spots and it isn't unusual();
# the usual match above when there are too few, or when the measured one is unusual() (Aqua measured a slope of 0.29 on
# Dec 15 and was thrown away, clear Dec 12-13 looks and all, while Sentinel-3 saw only cloud); left out only when the usual
# match is unusual too or still leaves it more than 1.5 times off Sentinel-3 where both saw. The hidden-look test below
# still drops any of them that makes the map worse.
match = {}
for s_ in VIIRS:
    pairs = {}
    for d_, V_ in viirs_d[s_].items():
        if d_ not in olci_d: continue
        m_ = sea & ~np.isnan(olci_d[d_]) & ~np.isnan(V_)
        if m_.sum() >= 50: pairs[d_] = (V_[m_], olci_d[d_][m_])
    m_, why = choose_match(s_, pairs, fit, DEFAULT_FIT[s_])
    if why: print(f"{NAME[s_]}: {why}")
    if m_ is not None: match[s_] = {**m_, "pairs": pairs}
def lodo(s_, skip):
    """the match without day `skip` (so the hidden-look test never grades a day with a match fitted on it)"""
    m_ = match[s_]; rest = [p_ for d_, p_ in m_["pairs"].items() if d_ != skip]
    if m_["measured"] and sum(len(p_[0]) for p_ in rest) >= 300: return fit(s_, rest)[:2]
    return (m_["off"], m_["slope"])
def vday(d_, offs):
    S_ = [o_[0] + o_[1] * viirs_d[s_][d_] for s_, o_ in offs.items() if d_ in viirs_d[s_]]
    return mean_of(S_) if S_ else None
def merged(d_, offs):
    """Sentinel-3 where it saw the water that day; the afternoon satellites (matched) only where Sentinel-3 didn't (blended over
    0.1 deg at Sentinel-3's west edge, big_cfg.join_s3_edge)"""
    O_, V_ = olci_d.get(d_), (vday(d_, offs) if offs else None)
    if O_ is None or V_ is None: return O_ if V_ is None else V_
    return join_s3_edge(O_, V_)   # no seam at Sentinel-3's west edge, 120.04 W (big_cfg.py)
alld = sorted(set(olci_d) | {d_ for s_ in match for d_ in viirs_d[s_]})
def hidden_test(sats):
    """Hidden-look test, like the hidden-buoy test for the temps: hide each clear Sentinel-3 day and rebuild the map "as of"
    that day from everything else up to it (each spot's newest clear look over the previous 10 days), with and without these
    afternoon satellites. Graded against the hidden day on the spots the Sentinel-3-only map covers, in log10 units (0.1 = a
    factor of 1.26)."""
    ht = {"days": 0, "better": 0, "worse": 0, "e0": [], "e1": [], "new": 0}
    for D_ in (sorted(olci_d) if sats else []):
        truth = olci_d[D_]; tm = ~np.isnan(truth) & sea
        if tm.sum() < 300: continue
        offs = {s_: lodo(s_, D_) for s_ in sats}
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
    return ht
# Each afternoon satellite stays unless its own test shows it making the map more than 5% worse (a sensor or processing fault
# would show up here), and the ones kept stay unless their test together does; with fewer than 3 days to test, they stay on
# the strength of the Nov-Dec 2026 tests (VIIRS: closer on 7 of 11 hidden days, worse on 1).
fine = lambda h: h["days"] < 3 or h["m1"] <= h["m0"] * 1.05
solo = {s_: hidden_test([s_]) for s_ in match} if len(match) > 1 else {}
kept = [s_ for s_ in match if s_ not in solo or fine(solo[s_])]
ht = hidden_test(kept or list(match))
use_viirs = bool(kept) and fine(ht)
offs = {s_: (match[s_]["off"], match[s_]["slope"]) for s_ in kept} if use_viirs else {}
strip = lambda h: {k: v for k, v in h.items() if k not in ("e0", "e1")}
rep["viirs"] = {"files": VIIRS, "used": use_viirs, "kept": kept if use_viirs else [],
                "match": {s_: {k: v for k, v in m_.items() if k != "pairs"} for s_, m_ in match.items()},
                "test": strip(ht), "solo": {s_: strip(h_) for s_, h_ in solo.items()}}
print("VIIRS:", rep["viirs"])
day = {}
for d_ in alld:
    O_ = olci_d.get(d_); M_ = merged(d_, offs)
    if M_ is None: continue
    src = np.where(np.isnan(M_), -1, 1)
    if O_ is not None: src[~np.isnan(O_)] = 0
    used = sorted(set(p["sat"] for p in passes if p["date"] == d_ and p["cov"] > 0 and (p["sat"] in ("S3A", "S3B") or p["sat"] in offs)))
    # R: each sensor's own calibrated values (Sentinel-3 where it saw, the matched fill elsewhere), before join_s3_edge's
    # shift and feather toward Sentinel-3's level; same cells as A. Break detection reads R, the map shows A (plans/chl-fronts.md)
    V_ = vday(d_, offs) if offs else None
    R_ = M_ if O_ is None or V_ is None else np.where(np.isnan(O_), V_, O_)
    day[d_] = {"A": M_, "R": R_, "src": src, "sats": used, "cov": float((~np.isnan(M_) & sea).sum() / NSEA),
               "covO": 0.0 if O_ is None else float((~np.isnan(O_) & sea).sum() / NSEA)}
keep = [k for k in sorted(day) if day[k]["cov"] >= 0.10][-7:]
if ALONE and (not keep or (pd.Timestamp.now("UTC").tz_localize(None) - pd.Timestamp(keep[-1]) - pd.Timedelta(hours=20)) > pd.Timedelta(hours=120)):   # (20: about 1 PM Pacific that day)
    raise SystemExit("NOAA-21 alone: no day under 5 days old is clear enough for a map")   # daily.yml drops the map and heads.py says so
print("days kept:", [(k, round(day[k]["cov"] * 100), round(day[k]["covO"] * 100)) for k in keep])
PM = use_viirs and any(day[k]["cov"] - day[k]["covO"] >= 0.005 for k in keep)   # afternoon looks are in the map
def nsmooth(A, s):
    m = ~np.isnan(A); num = gaussian_filter(np.where(m, A, 0.0), s); den = gaussian_filter(m.astype(float), s); return np.where(m, num / np.maximum(den, 1e-9), np.nan)
def cgrad(A):
    S_ = nsmooth(A, 1.0); fullm = uniform_filter((~np.isnan(A)).astype(float), 3) > 0.999
    gy, gx = np.gradient(np.where(np.isnan(S_), 0, S_), RES * KY / 1.852, RES * KX / 1.852); return np.where(fullm & OFF, np.hypot(gx, gy), np.nan)
comp = np.full((NY, NX), np.nan); age = np.full((NY, NX), -1); csrc = np.full((NY, NX), -1)
raw_comp = np.full((NY, NX), np.nan)   # the composite's cells in each sensor's own calibrated values (day[k]["R"]), for breaks only
for n, k in enumerate(keep):
    A = nsmooth(day[k]["A"], 0.7); m = ~np.isnan(A); comp[m] = A[m]; age[m] = n; csrc[m] = day[k]["src"][m]
    raw_comp[m] = day[k]["R"][m]
# The pass time for the app's label ("Color 12 PM"; Kyle, Dec 29, 2026): only when PACE alone saw most of the newest day's water, before the other satellites'
# files arrive, and one crossing saw nearly all of that (it is often in view twice, 100 minutes apart). "t" is the file that saw the most, "pct" its day's share of all the colored water on the map.
cpass = None
if "PC" in offs and keep and keep[-1] in viirs_d["PC"]:
    others_ = [np.zeros(sea.shape, bool)] + [~np.isnan(viirs_d[s_][keep[-1]]) for s_ in offs if s_ != "PC" and keep[-1] in viirs_d[s_]]
    new_ = sea & (age == len(keep) - 1); own_ = new_ & (csrc == 1) & ~np.logical_or.reduce(others_)
    if own_.sum() > 0.5 * new_.sum():
        pc_ = [p for p in passes if p["sat"] == "PC" and p["date"] == keep[-1]]; t_ = max(pc_, key=lambda p: p["cov"])["t"]
        saw_ = np.logical_or.reduce([~np.isnan(p["A"]) for p in pc_ if abs(p["t"] - t_) <= pd.Timedelta(minutes=15)])   # its crossing: NASA cuts the files every 5 minutes
        if (own_ & saw_).sum() >= 0.9 * own_.sum(): cpass = {"t": t_.strftime("%Y-%m-%dT%H:%MZ"), "pct": round(100 * float(own_.sum() / (sea & (age >= 0)).sum()))}
comp[~sea] = np.nan; age[~sea] = -1; csrc[~sea] = -1
def front_gradient(raw, look):
    """break strength inside one look (one day, and Sentinel-3 or the afternoon fill): each look is kept apart through both
    smoothing passes, and cgrad also needs the surrounding 3x3 cells in that look, so a join between looks (another day, or
    Sentinel-3 beside the fill) is never read as a front"""
    out = np.full(raw.shape, np.nan)
    for key in np.unique(look[look >= 0]):
        mask = look == key
        grad = cgrad(nsmooth(np.where(mask, raw, np.nan), 0.7))
        out[mask] = grad[mask]
    return out
maps = [nsmooth(day[k]["A"], 0.7) for k in keep] + [comp]
shares = {keep[n]: round(100 * float((age == n).sum() / max(1, (age >= 0).sum()))) for n in range(len(keep))}
main = max(shares, key=shares.get); newest = keep[-1]
labs = [lab(k) for k in keep] + [f"newest clear look (mostly {lab(main)})"]
short = [lab(k) for k in keep] + [f"mostly {lab(main)}"]
ticks = [str(int(k[8:10])) for k in keep] + ["new"]
covs = [day[k]["cov"] for k in keep] + [float((~np.isnan(comp) & sea).sum() / NSEA)]
def names(sats):   # "NOAA-20", "NOAA-20 and NOAA-21", "NOAA-20, NOAA-21 and Aqua MODIS"
    n_ = [NAME[s] for s in FILL if s in sats]
    return "" if not n_ else n_[0] if len(n_) == 1 else ", ".join(n_[:-1]) + " and " + n_[-1]
def by(sats, sep, kind):   # the afternoon satellites in a map: short for the app's note, long for the stamp
    v = [s for s in ("N20", "N21") if s in sats]
    p_ = ([("NOAA-20/21" if len(v) == 2 else NAME[v[0]]) + (" VIIRS" if kind else "")] if v else []) + ([("Aqua MODIS" if kind else "Aqua")] if "AQ" in sats else [])
    if "PC" in sats: p_.append("PACE OCI" if kind else "PACE")
    return sep.join(p_)
def note(k):
    o = [s for s in day[k]["sats"] if s.startswith("S3")]; v = [s for s in day[k]["sats"] if s in FILL]
    add, clr = day[k]["cov"] - day[k]["covO"], f"{round(day[k]['cov'] * 100)}% of the water clear of cloud."
    po = f"{' and '.join('Sentinel-' + s[1:] for s in o)} pass{'es' if len(o) > 1 else ''}, mid-morning"
    pv = f"{names(v)} {'afternoon' if 'AQ' in v else 'early afternoon'}" + (" (estimated calibration)" if day[k].get("est") else "")
    if o and v and add >= 0.005: return f"{po}, with {pv} filling in {round(add * 100)}% more; {clr}"
    if o: return f"{po}; {clr}"
    return f"{pv}; {clr}" if ALONE else f"{pv} only (no clear morning look); {clr}"
# A day built mostly from satellites on their usual match (DEFAULT_FIT: too few shared spots, or a measured match too large to
# trust) says so (Dec 15, 2026): more than half of its clear water comes only from them. "Aqua", "NOAA-20"... or None, per day;
# the app shows "Dec 13 (Aqua, estimated calibration)" (make_app_data.py: chl.est).
EST = [s_ for s_ in offs if not match[s_]["measured"]]
for d_ in day:
    est_ = [s_ for s_ in EST if d_ in viirs_d[s_]]; day[d_]["est"] = None
    if not est_: continue
    Vm = vday(d_, {s_: o_ for s_, o_ in offs.items() if s_ not in EST})
    only = sea & (day[d_]["src"] == 1) & (True if Vm is None else np.isnan(Vm))
    if only.sum() > 0.5 * (sea & ~np.isnan(day[d_]["A"])).sum(): day[d_]["est"] = by(est_, " + ", False)
notes = [note(k) for k in keep]
notes.append("Each spot shows its newest clear reading: " + ", ".join(f"{lab(k)} {shares[k]}%" for k in keep if shares[k] > 0) + ".")
def contour(field, level, km):
    fig, ax = plt.subplots(); cs = ax.contour(lons, lats, field, levels=[level]); out = []
    for s in cs.allsegs[0]:
        if len(s) < 4: continue
        if np.hypot(np.diff(s[:, 0]) * KX, np.diff(s[:, 1]) * KY).sum() >= km: out.append([[round(float(x), 4), round(float(y), 4)] for x, y in s])
    plt.close(fig); return out
G = [front_gradient(day[k]["R"], day[k]["src"]) for k in keep]
G.append(front_gradient(raw_comp, np.where(age >= 0, age * 2 + np.maximum(csrc, 0), -1)))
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
def reads(s_, m_):
    """how an afternoon satellite reads against Sentinel-3, in words"""
    if s_ in LINEAR:
        r_ = lambda x: 10 ** (x - (m_["off"] + m_["slope"] * x))   # its reading over Sentinel-3's where it reads 10^x
        lvl = f"about {r_(-1.0):.1f} times Sentinel-3's level in blue water and {r_(0.0):.1f} times in green (so it is matched with a line, not a shift)"
    else: lvl = f"{10 ** -m_['off']:.2f} times Sentinel-3's level"
    if m_["measured"]: return (f"read {lvl} on {m_['n']:,} spots both saw clear the same day ({m_['days']} days), "
                               f"and once matched the two typically agree within a factor of {10 ** m_['spread']:.2f}")
    if m_.get("fallback"): return (f"measured a match on {m_['n']:,} spots both saw clear ({m_['fallback']['off']:+.2f} + {m_['fallback']['slope']:.2f} times its reading, in log10 units) "
                                   f"that is too large to trust, so its usual match ({lvl}) was used, an estimated calibration")
    return f"shared only {m_['n']} clear spots with Sentinel-3, so its usual match ({lvl}) was used"
nO = sum(1 for p in P if p["sat"] in ("S3A", "S3B")); nA = sum(1 for p in P if p["sat"] == "AQ"); nP = sum(1 for p in P if p["sat"] == "PC"); nV = len(P) - nO - nA - nP
PMS = sorted({s for k in keep for s in day[k]["sats"] if s in FILL}, key=list(FILL).index) if PM else []
vtxt = ""
if match:
    vtxt = "Afternoon fill: " + "; ".join(f"{NAME[s_]} {reads(s_, m_)}" for s_, m_ in match.items()) + ". "
    if ht["days"]: vtxt += (f"Hidden-look test (hide each clear Sentinel-3 day and rebuild the map from the other looks, {ht['days']} days): typical miss a factor of "
                            f"{ht['x1']:.2f} with the afternoon satellites vs {ht['x0']:.2f} without; closer on {ht['better']} days, further on {ht['worse']}"
                            + ("" if use_viirs else ", so the afternoon satellites were left out this run") + ". ")
    out_ = [s_ for s_ in match if s_ not in kept]
    if use_viirs and out_: vtxt += f"{names(out_)} left out this run: on {'its' if len(out_) == 1 else 'their'} own the same test made the map worse. "
what_pm = " and ".join(([f"{names([s for s in PMS if s not in ('AQ', 'PC')])} VIIRS (750 m pixels sampled every 2 km, early afternoon)"] if set(PMS) - {"AQ", "PC"} else [])
                       + (["NASA's Aqua MODIS (1 km pixels sampled every 2.5 km, afternoon)"] if "AQ" in PMS else [])
                       + (["NASA's PACE OCI (1 km pixels averaged every 2.5 km, around midday to early afternoon)"] if "PC" in PMS else []))
cstats = {"stamp": f"Sentinel-3 OLCI{' + ' + by(PMS, ' + ', True) if PM else ''}, newest clear look mostly {lab(main)}" + (f", latest patches {lab(newest)}" if newest != main else ""),
          "range": rng(keep[0], keep[-1]),
          "what": ("Copernicus Sentinel-3A and 3B OLCI chlorophyll: 300 m pixels sampled every 2 km chart-wide and every 1 km between Laguna and Leucadia; mid-morning passes"
                   + (f"; where those were cloudy, {what_pm} matched to Sentinel-3's level" if PM else "")),
          "check": ("Cloud on each pass; each pixel vs its neighbors; pixels touching cloud dropped; the same spot from one clear day to the next"
                    + ("; each afternoon satellite matched to Sentinel-3 on spots both saw clear the same day, and dropped if a hidden-look test says it makes the map worse" if match else "")),
          "result": (f"{nO} Sentinel-3 passes" + (f", {nV} VIIRS passes" if nV else "") + (f", {nA} Aqua MODIS days" if nA else "") + (f", {nP} PACE OCI passes" if nP else "") + f" {rng(dates[0], dates[-1])}: {len(keep)} days were at least 10% clear ({', '.join(lab(k) for k in keep)}). "
                     f"Dropped {sum(p['speckle'] for p in P)} pixels more than 3 times off their neighbors. "
                     + (f"Between clear days the same spot typically changed by a factor of {10 ** float(np.median(noise)):.2f}. " if noise else "")
                     + vtxt + ("No buoy here measures chlorophyll, so Sentinel-3 itself is the yardstick" if ht["days"] else "No buoy here measures chlorophyll, so there is nothing to score it against"))}
if ALONE:
    cstats.update(stamp=f"NOAA-21 VIIRS alone (estimated calibration), newest clear look mostly {lab(main)}" + (f", latest patches {lab(newest)}" if newest != main else ""),
                  what="NOAA-21 VIIRS chlorophyll: 750 m pixels sampled every 2 km, early afternoon; Sentinel-3 isn't arriving, so its level comes from NOAA-21's usual match to it",
                  check="Cloud on each pass; each pixel vs its neighbors; pixels touching cloud dropped; the same spot from one clear day to the next",
                  result=cstats["result"].replace("0 Sentinel-3 passes, ", "", 1))
clede = (f"Water color is older than the temps: the newest clear satellite look is mostly {lab(main)}"
         + (f" (patches to {lab(newest)})" if newest != main else "") + f". Clear water under 0.2 mg/m³ covered {round(100 * blue.sum() / max(1, clear.sum()))}% of the clear water"
         + (", with green water along the beach" if green.any() else "") + (f"; Box Canyon sat in {cls(box)} water ({box:.2f})." if box else "."))
out = {"cdays": keep + ["comp"], "clabs": labs, "cshort": short, "cticks": ticks, "cnotes": notes, "crange": crange,
       "ccube": maps, "cbrk": cbrk, "cedge": cedge, "cbrkCell": cb, "cedgeCell": edge, "cage": age, "cagedays": [lab(k) for k in keep], "cstats": cstats, "clede": clede,
       **({"cs3": False} if ALONE else {}),   # no Sentinel-3 in this map
       **({"cpass": cpass} if cpass else {}),   # the newest day is mostly one PACE pass: when, and its share of the map
       "cpm": bool(PM), "cpmBy": by(PMS, " + ", False) if PM else None,
       "cest": [day[k]["est"] for k in keep]}   # per day: the satellites on their usual match it is mostly built from, or None   # afternoon looks are in the map, and whose (for the app's note)
np.save("b_chl_comp.npy", comp)
import pickle; pickle.dump(out, open("b_chl.pkl", "wb"))
print(json.dumps({"viirs_used": use_viirs, "afternoon_in_map": bool(PM), "afternoon_sats": PMS, "shares": shares, "core": int(core.sum()), "edge": int(edge.sum()), "cbrk_lines": [len(c) for c in cbrk], "cbrk_cells": [int((np.nan_to_num(g) >= CT).sum()) for g in G], "crange_mg": [round(10 ** x, 3) for x in crange],
                  "blue_pct": round(100 * blue.sum() / max(1, clear.sum())), "box": box}, indent=1)); print(cstats); print(clede)
