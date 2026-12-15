"""The water-color map's seam at Sentinel-3's west edge (Kyle, Dec 12: "map seam near 120 W"). Offline, made-up arrays.
Sentinel-3's West Coast sector stops at 120.036 W (fetch.S3_WEST); west of it only the afternoon satellites (VIIRS etc.) see
the water, so each day's map met them at a straight line, and their difference in level showed as a vertical band.
- across the edge, the column-to-column jump is no bigger than the field's own column-to-column change (a level offset that
  is the same along the coast, and one that changes with latitude)
- far from the edge each sensor's values are unchanged; where neither saw the water it stays empty
- where Sentinel-3 is cloudy just east of the edge the fill's shift fades out (no new step); far east the fill is as before, and a row where Sentinel-3 has data west of
  the edge (not the sector edge) merges exactly as before
- big_cfg's edge is fetch.py's S3_WEST, and big_chl.py merges with it

    python3 tools/test_chl_seam.py
"""
import os, re, sys
import numpy as np
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import big_cfg
OLD = lambda O, V, jw: np.where(np.isnan(O), V, O)        # the merge before this change: Sentinel-3 wins, the fill elsewhere
join = getattr(big_cfg, "join_s3_edge", None) or OLD
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {got}"))
    if not ok: fails.append(name)

NY, NX, JW = 160, 140, 60                                   # the edge at column 60 of a made-up 0.01-degree grid
I, J = np.mgrid[0:NY, 0:NX]
rng = np.random.default_rng(3)
T = -0.8 + 0.25 * np.sin(J / 9.0) * np.cos(I / 13.0) + 0.15 * np.cos(I / 21.0)   # log10 chlorophyll, smooth patches
def fields(off, noise=0.01):
    O = T + rng.normal(0, noise, T.shape); O[:, :JW] = np.nan                 # Sentinel-3: east of the edge only
    V = T + off + rng.normal(0, noise, T.shape)                               # the afternoon fill: everywhere, its own level
    return O, V
def col_jump(M, j0, j1):
    """mean over rows of |M[:, j+1] - M[:, j]| for each column pair j in [j0, j1)"""
    return np.nanmean(np.abs(np.diff(M[:, j0:j1 + 1], axis=1)), axis=0)
FAR_W, FAR_E = 45, 30                                       # columns this far from the edge are "far"
for name, off in (("same offset along the coast", 0.25 + 0 * I), ("offset changing with latitude", 0.10 + 0.25 * I / NY)):
    O, V = fields(off)
    M = join(O.copy(), V.copy(), JW)
    normal = max(col_jump(O, JW, NX - 1).max(), col_jump(V, 0, NX - 1).max())   # each sensor's own column-to-column change
    seam = col_jump(M, JW - FAR_W, JW + FAR_E)
    check(f"{name}: no step across the edge", seam.max() <= normal, (round(float(seam.max()), 3), round(float(normal), 3), int(JW - FAR_W + seam.argmax())))
    check(f"{name}: Sentinel-3 unchanged far east of the edge", np.array_equal(M[:, JW + FAR_E:], O[:, JW + FAR_E:]))
    check(f"{name}: the fill unchanged far west of the edge", np.array_equal(M[:, :JW - FAR_W], V[:, :JW - FAR_W]))

# honesty: where neither saw the water it stays empty; Sentinel-3 cloudy east of the edge: the fill there as before
O, V = fields(0.2 + 0 * I)
V[40:60, 10:30] = np.nan                                    # the fill cloudy far west
O[100:130, JW + 40:JW + 70] = np.nan                        # Sentinel-3 cloudy far east
V[100:110, JW + 40:JW + 50] = np.nan                        # and the fill too, in part of it
O[10:20, :] = np.nan; V[10:20, :] = np.nan                  # rows neither saw
M = join(O.copy(), V.copy(), JW)
neither = np.isnan(O) & np.isnan(V)
check("empty where neither sensor saw", np.array_equal(np.isnan(M), neither), int((np.isnan(M) != neither).sum()))
cl = np.isnan(O) & ~np.isnan(V); cl[:, :JW + FAR_E] = False
check("the fill unchanged where Sentinel-3 was cloudy far east", np.array_equal(M[cl], V[cl]))

# Sentinel-3 cloudy just east of its edge (review, Dec 15): the fill's local shift fades out eastward as it does westward, so no
# new step where the blend's columns end (before: V + shift for the first `feather` columns, then plain V)
O, V = fields(0.25 + 0 * I); O[60:100, JW:JW + 25] = np.nan                # cloudy rows 60-99, the first 25 columns east of the edge
M = join(O.copy(), V.copy(), JW)
normal = col_jump(V[60:100], 0, NX - 1).max()
seam = col_jump(M[60:100], JW - 1, JW + 24)                 # (the edge and east of it; west of it: the cases above)
check("Sentinel-3 cloudy just east of the edge: no step in the fill", seam.max() <= normal, (round(float(seam.max()), 3), round(float(normal), 3), int(JW - 1 + seam.argmax())))
# a row Sentinel-3 didn't see at all is merged exactly as before (no shift taken from the rows around it)
O, V = fields(0.25 + 0 * I); O[70, :] = np.nan; O[75:78, :] = np.nan
M = join(O.copy(), V.copy(), JW)
check("a row with no Sentinel-3 at all: the merge as before", all(np.array_equal(M[i], OLD(O, V, JW)[i], equal_nan=True) for i in (70, 75, 76, 77)))

# a row where Sentinel-3 has data west of the edge is not at the sector edge: merged exactly as before
O, V = fields(0.2 + 0 * I); O2 = O.copy(); O2[:, :JW] = T[:, :JW]            # Sentinel-3 everywhere (like the older tests' made-up files)
check("Sentinel-3 west of the edge: the merge as before", np.array_equal(join(O2.copy(), V.copy(), JW), OLD(O2, V, JW), equal_nan=True))

# the edge in big_cfg is fetch.py's, and big_chl.py uses it
src = open(os.path.join(ROOT, "pipeline", "fetch.py"), encoding="utf-8").read()
m = re.search(r"^S3_WEST = (-?[\d.]+)", src, re.M)
check("big_cfg.S3_WEST is fetch.py's", m and getattr(big_cfg, "S3_WEST", None) == float(m.group(1)), (m and m.group(1), getattr(big_cfg, "S3_WEST", None)))
check("the edge column is the first 0.01 column at or east of it", getattr(big_cfg, "S3_JW", None) == 57 and big_cfg.lons[57] >= -120.03625 > big_cfg.lons[56], getattr(big_cfg, "S3_JW", None))
bc = open(os.path.join(ROOT, "pipeline", "big_chl.py"), encoding="utf-8").read()
check("big_chl.py merges with join_s3_edge", "join_s3_edge(" in bc)

print("ALL PASS" if not fails else f"FAIL {fails}"); sys.exit(1 if fails else 0)
