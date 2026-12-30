"""Write site/data.json for the big chart. Big arrays are packed as base64 int16/uint8 strings ("i16:..."/"u8:...")."""
import warnings
import json, math, os, base64, pickle, numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.ndimage import binary_closing, gaussian_filter, distance_transform_edt
from big_cfg import *
sea = np.load("b_sea.npy"); ds = np.load("b_ds.npy"); depth = np.load("b_depth.npy"); base = json.load(open("b_base.json"))
cube = np.load("b_cube.npy"); SC = np.load("b_SC.npy"); best = np.load("b_bestF.npy"); dd = json.load(open("b_days.json")); rep = json.load(open("b_model.json"))
i16 = lambda a: "i16:" + base64.b64encode(np.clip(np.rint(np.asarray(a, float)), -32768, 32767).astype("<i2").tobytes()).decode()
u8 = lambda a: "u8:" + base64.b64encode(np.clip(np.rint(np.asarray(a, float)), 0, 255).astype("u1").tobytes()).decode()
_b64 = lambda a, dt: base64.b64encode(np.asarray(a).astype(dt).tobytes()).decode()
def T(A):        # temperatures: 0.1 F steps from 55 F in one byte, 255 = no data  (page unpacks to F x 100)
    A = np.asarray(A, float).ravel(); v = np.clip(np.rint((A - 55) * 10), 0, 254); v[np.isnan(A)] = 255; return "t8:" + _b64(v, "u1")
def T15(A):      # the same temperatures on the wider scale Baja's map uses: 0.15 F steps from 50 F (50.0 to 88.1 F), 255 = no data.
    # v0.18.4: T() stops at 55 and 80.4 F, so spring upwelling off Point Conception and a hot August would read wrong. App versions from before
    # Dec 7, 2026 can't read this scale, so both go out for now: "fused" for them, "fused15" for everyone else.
    A = np.asarray(A, float).ravel(); v = np.clip(np.rint((A - 50) / 0.15), 0, 254); v[np.isnan(A)] = 255; return "t15:" + _b64(v, "u1")
def T16(A):      # the day maps' scale (Dec 15 review): 0.16 F steps from 45 F (45.0 to 85.6 F, all of the chart's water through the year), 255 = no data.
    # The day maps (cube, scube) and so history.json were on T(), which pins everything under 55 F to 55.0 (spring upwelling off Point Conception).
    # An app from before Dec 15, 2026 has no t16 in its unpack() (it would read t16 as chlorophyll), and the iPhone app keeps its own app.js
    # while reading the live site's data, so as with fused/fused15 both go out: "cube"/"scube" (t8) as before, "cube16"/"scube16" (t16).
    A = np.asarray(A, float).ravel(); v = np.clip(np.rint((A - 45) / 0.16), 0, 254); v[np.isnan(A)] = 255; return "t16:" + _b64(v, "u1")
def C8(A):       # log10 chlorophyll: steps of 1/60 from -2, 255 = no data  (page unpacks to log10 x 1000)
    A = np.asarray(A, float).ravel(); v = np.clip(np.rint((A + 2) * 60), 0, 254); v[np.isnan(A)] = 255; return "c8:" + _b64(v, "u1")
g8 = lambda A: "g8:" + _b64(np.clip(np.rint(np.nan_to_num(np.asarray(A, float).ravel()) * 100), 0, 255), "u1")     # gradient F/nm x100 (page unpacks to x1000)
i8 = lambda A: "i8:" + _b64(np.clip(np.asarray(A).ravel(), -128, 127), "i1")
def _rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; d = np.abs((b - a)[0] * (pts[:, 1] - a[1]) - (b - a)[1] * (pts[:, 0] - a[0])) / (np.hypot(*(b - a)) + 1e-12); i = int(np.argmax(d))
    if d[i] > eps: return np.vstack([_rdp(pts[:i + 1], eps)[:-1], _rdp(pts[i:], eps)])
    return np.array([a, b])
def thin(lines, tol=0.0012):
    out = []
    for l in lines:
        a_ = np.array(l, float)
        if len(a_) > 3 and np.allclose(a_[0], a_[-1]):   # a closed ring (an eddy's isotherm): split at its farthest point first, or the
            k = int(np.argmax(np.hypot(*(a_ - a_[0]).T)))   # two identical ends make every point look on the line and the ring vanishes
            s_ = np.vstack([_rdp(a_[:k + 1], tol)[:-1], _rdp(a_[k:], tol)])
        else: s_ = _rdp(a_, tol) if len(l) > 2 else a_
        if len(s_) >= 2: out.append([[round(float(x), 4), round(float(y), 4)] for x, y in s_])
    return out
def cont(field, levels, minlen=4):
    fig, ax = plt.subplots(); cs = ax.contour(lons, lats, np.ma.masked_invalid(field), levels=levels); out = []
    for lev, sl in zip(cs.levels, cs.allsegs):
        out.append({"f": float(lev), "lines": thin([[[round(float(x), 4), round(float(y), 4)] for x, y in s] for s in sl if len(s) > minlen and np.hypot(np.diff(s[:, 0]) * KX, np.diff(s[:, 1]) * KY).sum() >= 3.0])})
    plt.close(fig); return out
def grad(f, smooth=0.0):
    g = f
    if smooth:
        nanm = np.isnan(f); idx = distance_transform_edt(nanm, return_distances=False, return_indices=True); g = np.where(nanm, np.nan, gaussian_filter(f[idx[0], idx[1]], smooth))
    gy, gx = np.gradient(g, RES * KY / 1.852, RES * KX / 1.852); return np.hypot(gx, gy)
def longlines(ls, km=2.5):
    return thin([l for l in ls if np.hypot(np.diff(np.array(l)[:, 0]) * KX, np.diff(np.array(l)[:, 1]) * KY).sum() >= km])
OFF = sea & (ds > 0.6)
lvq = lambda f: [x / 4 for x in range(int(np.ceil(np.nanmin(f[sea]) * 4)), int(np.floor(np.nanmax(f[sea]) * 4)) + 1)]
lvh = lambda f: [x / 2 for x in range(int(np.ceil(np.nanmin(f[sea]) * 2)), int(np.floor(np.nanmax(f[sea]) * 2)) + 1)]
out = {"bbox": [LON0, LAT0, LON1, LAT1], "res": RES, "nx": NX, "ny": NY}
bm = np.where(sea, best, np.nan); gB = grad(bm, 1.0)
out["fused"] = T(best); out["fused15"] = T15(best); out["isoFused"] = cont(bm, lvq(best)); out["grad"] = g8(gB)
BLEND_ONLY = bool(rep["best"].get("blendOnly"))   # no sharp map this build (big_model.py, SFC_BLEND_FALLBACK): no breaks are drawn
# The breaks stand only on water the sharp map saw on the day the chart is from (Dec 26, 2026), as each day's own breaks do (brkSharp below).
# Under cloud the chart is the blend plus the nearest clear water's correction, which jumps where the nearest patch changes: smooth water
# got a steep edge there, and a break nobody saw. The temperatures are unchanged. Gaps up to 4 cells across
# (one or two lost pixels; a little more on a diagonal) count as seen, or each lost pixel on a steep slope would get a ring of its own. tools/test_break_clouds.py.
seen = np.zeros(sea.shape, bool) if BLEND_ONLY else ~np.isnan(SC[dd["sdays"].index(rep["best"]["fromSharp"])])
seen = binary_closing(np.pad(seen, 5), np.ones((5, 5)))[5:-5, 5:-5]
gK = np.where(OFF, np.nan_to_num(grad(np.where(seen, bm, np.nan), 1.0)), 0) if seen.any() else np.zeros(sea.shape)
out["brk"] = longlines(cont(gK, [0.22], 5)[0]["lines"]) if seen.any() else []
nS = len(dd["sdays"]); gS = [np.where(np.isnan(g), 0, g) for g in (grad(SC[k], 1.0) for k in range(nS))]
cntS = sum(((g >= 0.22) & OFF).astype(int) for g in gS) if nS else np.zeros(sea.shape, int)
out["sdays"] = dd["sdays"]; out["scube"] = [T(SC[k]) for k in range(nS)]; out["scube16"] = [T16(SC[k]) for k in range(nS)]
out["isoSharp"] = [cont(SC[k], lvh(SC[k])) if (~np.isnan(SC[k]) & sea).sum() > 2000 else [] for k in range(nS)]
out["brkSharp"] = [longlines(cont(np.where(OFF, gS[k], 0), [0.22], 5)[0]["lines"]) for k in range(nS)]
out["cntS"] = u8(np.where(sea, cntS, 0).ravel()); REP_S = 3 if nS >= 5 else 2
out["steadyS"] = longlines(cont(np.where(OFF, cntS, 0).astype(float), [REP_S - 0.5], 3)[0]["lines"], 2.0) if nS else []
nB = len(dd["days"]); gM = [grad(cube[k]) for k in range(nB)]; cnt = sum(((g >= 0.22) & OFF).astype(int) for g in gM); REP_B = 4 if nB >= 6 else 3
out["days"] = dd["days"]; out["cube"] = [T(cube[k]) for k in range(nB)]; out["cube16"] = [T16(cube[k]) for k in range(nB)]
out["isoDays"] = [cont(np.where(sea, cube[k], np.nan), lvh(cube[k])) for k in range(nB)]
out["brkDays"] = [longlines(cont(np.where(OFF, gM[k], 0), [0.22], 5)[0]["lines"]) for k in range(nB)]
out["cnt"] = u8(np.where(sea, cnt, 0).ravel()); out["steady"] = longlines(cont(np.where(OFF, cnt, 0).astype(float), [REP_B - 0.5], 3)[0]["lines"], 2.0)
out["weekChange"] = round(float(cube[-1][sea].mean() - cube[0][sea].mean()), 2)
# ---------- buoys ----------
B = []
for s, x in rep["buoys"].items():
    B.append({"id": s, "lat": round(x["lat"], 4), "lon": round(x["lon"], 4), "f": x["latest_f"], "t": x["latest_utc"], "f24": x["f24"], "fresh": True, "used": True, "shore_km": x["dmain_km"], "name": x["name"]})
use = B; bx = np.array([b["lon"] for b in use]); by = np.array([b["lat"] for b in use]); bf = np.array([b["f24"] for b in use])
noise = np.full(len(use), 0.15); Dn = 12.0; dmain = np.load("b_dmain.npy")
bd = np.minimum(np.array([b["shore_km"] for b in use]), Dn) / Dn; Wt = 1 / noise ** 2; A = np.c_[np.ones_like(bd), bd]
coef = np.linalg.solve(A.T @ (A * Wt[:, None]), A.T @ (Wt * bf)); resid = bf - (coef[0] + coef[1] * bd); sf, Ls = 0.55, 25.0
kern = lambda x1, y1, x2, y2: sf ** 2 * np.exp(-0.5 * (((x1[:, None] - x2[None, :]) * KX) ** 2 + ((y1[:, None] - y2[None, :]) * KY) ** 2) / Ls ** 2)
K = kern(bx, by, bx, by) + np.diag(noise ** 2); Ki = np.linalg.inv(K); Ks = kern(LON.ravel(), LAT.ravel(), bx, by)
gd = np.minimum(dmain.ravel(), Dn) / Dn; temp = (coef[0] + coef[1] * gd + Ks @ (Ki @ resid)).reshape(NY, NX)
var = sf ** 2 - np.einsum("ij,jk,ik->i", Ks, Ki, Ks); std = np.sqrt(np.maximum(var, 0) + 0.15 ** 2).reshape(NY, NX)
out["buoys"] = B; out["temp"] = T(temp); out["std"] = u8(std.ravel() * 100); out["iso"] = cont(np.where(sea, temp, np.nan), lvq(temp))
# ---------- base ----------
out["land"] = base["land"]; out["rings"] = base["rings"]; out["contFm"] = base["contFm"]; out["contM"] = base["contM"]
out["depth"] = i16(np.clip(depth, 0, 32000).ravel()); out["sea"] = u8(sea.ravel())
# ---------- summary ----------
m = (cntS >= REP_S) & OFF
if m.any():
    with warnings.catch_warnings():   # cells no sharp map saw clear come out NaN, quietly
        warnings.simplefilter("ignore", RuntimeWarning); gm = np.nanmean(np.where(np.array([~np.isnan(SC[k]) for k in range(nS)]), np.array(gS), np.nan), axis=0)
    i, j = np.unravel_index(np.nanargmax(np.where(m, gm, -1)), m.shape)
    out["edge"] = {"lat": round(float(lats[i]), 3), "lon": round(float(lons[j]), 3), "days": int(cntS[i, j]), "of": nS, "off": round(float(ds[i, j]), 1)}
else:
    out["edge"] = None
i, j = np.unravel_index(np.argmin(np.where(sea & (ds > 0.3), best, 99)), best.shape)
out["coolest"] = {"lat": round(float(lats[i]), 3), "lon": round(float(lons[j]), 3), "f": round(float(best[i, j]), 2), "off": round(float(ds[i, j]), 1)}
i, j = np.unravel_index(np.argmax(np.where(sea, best, -99)), best.shape)
out["warmest"] = {"lat": round(float(lats[i]), 3), "lon": round(float(lons[j]), 3), "f": round(float(best[i, j]), 2), "off": round(float(ds[i, j]), 1)}
band = lambda lo, hi: round(float(best[sea & (ds >= lo) & (ds < hi)].mean()), 2)
out["bands"] = {"in": band(0, 1.5), "mid": band(1.5, 5), "out": band(5, 10), "far": band(10, 25), "deep": band(25, 999), "at4": band(3.5, 5)}
_lo = [best[sea].min(), cube[:, sea].min()] + ([np.nanmin(SC[:, sea])] if nS else []); _hi = [best[sea].max(), cube[:, sea].max()] + ([np.nanmax(SC[:, sea])] if nS else [])
out["range"] = [round(float(min(_lo)), 2), round(float(max(_hi)), 2)]
out["stats"] = {"buoyEnd": rep["best"]["buoyEnd"], "fromSharp": rep["best"]["fromSharp"], "w": rep["W"], "loo": rep["wtest"][str(rep["W"])]["loo"],
                "looMax": rep["wtest"][str(rep["W"])]["looMax"], "looN": rep["wtest"][str(rep["W"])]["n"], "nextDay": rep["wtest"][str(rep["W"])]["nextDay"],
                "wtest": rep["wtest"], "mur": rep["mur"], "sharp": rep["sharp"], "miss": rep["miss"], "swing": rep["swing"], "sharpPx": rep["sharp_px"],
                "repS": REP_S, "repB": REP_B, "resid": rep["best"]["resid"], "nbuoy": len(B),
                **({"src": "blend", "blendDay": rep["best"]["blendDay"]} if BLEND_ONLY else {})}
order = ["bbox", "res", "nx", "ny", "range", "edge", "coolest", "warmest", "bands", "weekChange", "stats", "days", "sdays", "buoys", "land", "rings", "sea",
         "temp", "std", "fused", "fused15", "grad", "cnt", "cntS", "depth", "contFm", "contM", "iso", "isoFused", "brk", "steady", "steadyS",
         "cube", "isoDays", "brkDays", "scube", "isoSharp", "brkSharp", "cube16", "scube16"]
if "seen" in dd:
    order.append("seen")
    out["seen"] = dd["seen"]
if os.path.exists("b_chl.pkl"):
    ch = pickle.load(open("b_chl.pkl", "rb"))
    ch["ccube"] = [C8(np.where(~sea, np.nan, M)) for M in ch["ccube"]]
    ch["cbrkCell"] = u8(ch["cbrkCell"].ravel()); ch["cedgeCell"] = u8(ch["cedgeCell"].ravel()); ch["cage"] = i8(ch["cage"])
    ch["cbrk"] = [thin(c, 0.0012) for c in ch["cbrk"]]; ch["cedge"] = thin(ch["cedge"], 0.0012)
    order += list(ch.keys()); out.update(ch)
assert set(order) == set(out), set(order) ^ set(out)
with open("site/data.json", "w") as f:
    f.write("[\n" + ",\n".join(json.dumps({"k": k, "v": out[k]}, separators=(",", ":")) for k in order) + "\n]\n")
print("data.json bytes", os.path.getsize("site/data.json"))
for k in ("edge", "coolest", "warmest", "bands", "weekChange", "range"): print(k, out[k])
print("sharp repeat cells", int(m.sum()), "| blend repeat cells", int(((cnt >= REP_B) & OFF).sum()), "| best break cells", int((gK >= 0.22).sum()), "| brk lines", len(out["brk"]), "steadyS", len(out["steadyS"]))
np.save("b_cntS.npy", cntS); np.save("b_gB.npy", gB)
