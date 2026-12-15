"""Shared settings for the chart: Point Conception and the Santa Barbara Channel south to Isla San Martín, out past San Miguel,
San Nicolas, Tanner and Cortes Banks (v0.18; before it, Newport south, and west only to 119.6 W)."""
import math, numpy as np
LON0, LAT0, LON1, LAT1, RES = -120.60, 30.30, -115.80, 34.50, 0.01   # San Miguel Island and Point Conception to the coast, the Santa Barbara Channel south to San Martín Island
NX = int(round((LON1 - LON0) / RES)) + 1; NY = int(round((LAT1 - LAT0) / RES)) + 1
lons = np.round(LON0 + np.arange(NX) * RES, 4); lats = np.round(LAT0 + np.arange(NY) * RES, 4)
LON, LAT = np.meshgrid(lons, lats)
KX = 111.32 * math.cos(math.radians(33.28)); KY = 110.95      # same constants as the page
F = lambda c: c * 9 / 5 + 32
cell = lambda la, lo: (int(round((la - LAT0) / RES)), int(round((lo - LON0) / RES)))
def bil(A, la, lo):
    y = (la - LAT0) / RES; x = (lo - LON0) / RES; i, j = int(y), int(x); fy, fx = y - i, x - j
    return A[i, j] * (1 - fx) * (1 - fy) + A[i, j + 1] * fx * (1 - fy) + A[i + 1, j] * (1 - fx) * fy + A[i + 1, j + 1] * fx * fy
dm_ = lambda d, m: d + m / 60
# old Dana Point-Oceanside box (where the 0.01-degree chlorophyll and detailed depth windows already exist)
INNER = (-118.15, 33.00, -117.25, 33.56)
# Sentinel-3's West Coast sector stops at 120.036 W (fetch.py's S3_WEST, the same number); west of it only the afternoon
# satellites see the water. S3_JW: the first 0.01 column at or east of it (120.03 W).
S3_WEST = -120.03625; S3_JW = int(math.ceil(round((S3_WEST - LON0) / RES, 6)))
def unusual(a, b):
    """a match (log10 Sentinel-3 = a + b log10 satellite) that moves blue (0.1) or green (1.0) water by more than a factor of 3,
    or squeezes or stretches it oddly"""
    return not 0.3 <= b <= 1.5 or max(abs(a + (b - 1) * x) for x in (-1.0, 0.0)) > 0.5
BIAS_MAX = 1.5   # a satellite on its usual match must read within 1.5 times Sentinel-3 (median) on the spots both saw clear
def choose_match(s_, pairs, fit, default, n_min=300):
    """The level match for afternoon satellite s_ (big_chl.py), from pairs {day: (satellite log10, Sentinel-3 log10)} on spots
    both saw clear the same day. -> (match dict or None to leave it out, a line for the log or None).
    - at least n_min spots: the measured match (fit), measured True, unless it is unusual();
    - fewer: the usual match (default, measured in Nov-Dec 2026), measured False, as before;
    - a measured match that is unusual() (Dec 15, 2026: Aqua's measured slope 0.29, so its clear Dec 12-13 looks were thrown
      away while Sentinel-3 saw only cloud): the usual match stands in, measured False, with the refused line kept as
      "fallback", unless the usual match is unusual too, or, after it, the satellite's median on the shared spots is more than
      BIAS_MAX times off Sentinel-3's ("bias"): then it is left out. Either way the hidden-look test still judges it."""
    n_ = sum(len(p_[0]) for p_ in pairs.values()); nd = len(pairs)
    if n_ < n_min:
        a, b = default
        if unusual(a, b): return None, f"usual match {a:+.2f} + {b:.2f}x is too large to trust; left out"
        return {"off": a, "slope": b, "spread": None, "n": n_, "days": nd, "measured": False}, None
    a, b, sp = fit(s_, list(pairs.values()))
    if not unusual(a, b): return {"off": a, "slope": b, "spread": sp, "n": n_, "days": nd, "measured": True}, None
    why = f"match {a:+.2f} + {b:.2f}x is too large to trust"
    a0, b0 = default
    if unusual(a0, b0): return None, f"{why}, and so is its usual match; left out"
    x = np.concatenate([p_[0] for p_ in pairs.values()]); y = np.concatenate([p_[1] for p_ in pairs.values()])
    r = float(10 ** (np.median(a0 + b0 * x) - np.median(y)))
    if not 1 / BIAS_MAX <= r <= BIAS_MAX:
        return None, f"{why}, and on its usual match it still reads {r:.2f} times Sentinel-3 on the spots both saw; left out"
    return ({"off": a0, "slope": b0, "spread": None, "n": n_, "days": nd, "measured": False, "fallback": {"off": a, "slope": b}, "bias": r},
            f"{why}; its usual match {a0:+.3f} + {b0:.3f}x is used instead (reads {r:.2f} times Sentinel-3 on the spots both saw)")
def join_s3_edge(O, V, jw=S3_JW, feather=10, band=15, taper=40, rows=25, need=30):
    """Sentinel-3 (O) where it saw, the matched afternoon fill (V) where it didn't, both log10, without a seam at Sentinel-3's
    west edge (Kyle, Dec 12, 2026: "map seam near 120 W"). Before, the two met at a straight line there, so whatever level
    difference was left after the chart-wide match showed as a vertical band. In rows at the sector edge (Sentinel-3 has
    nothing west of column jw):
    - the fill is matched again locally: the median of Sentinel-3 minus the fill on spots both saw in the `band` columns just
      east of the edge, within `rows` rows (at least `need` spots, else no extra shift); that shift fades out over `taper`
      columns west of the edge, so the fill farther west is its own (chart-wide matched) reading; where Sentinel-3 is cloudy
      east of the edge, the shift fades out the same way over `taper` columns eastward (review, Dec 15: no new step where the
      blend's columns end)
    - over the first `feather` columns east of the edge, the two are blended, Sentinel-3's weight rising from 1/(feather+1)
      (its sector-edge pixels count least) to full; where only one saw, that one
    Nothing is filled where neither saw; outside these columns, in rows where Sentinel-3 has data west of jw, and in rows
    where it has no data at all, the result is the plain merge."""
    M = np.where(np.isnan(O), V, O)
    ny, nx = O.shape
    if jw <= 0 or jw >= nx: return M
    edge = np.all(np.isnan(O[:, :jw]), axis=1) & ~np.all(np.isnan(O), axis=1)   # (a row Sentinel-3 didn't see at all: as before)
    if not edge.any(): return M
    d = O[:, jw:jw + band] - V[:, jw:jw + band]; off = np.zeros(ny)
    for i in np.nonzero(edge)[0]:
        a, b = max(0, i - rows), i + rows + 1; w = d[a:b][edge[a:b]]; w = w[~np.isnan(w)]
        if len(w) >= need: off[i] = np.median(w)
    j = np.arange(nx)
    Vs = V + off[:, None] * np.clip(1 - np.abs(j - jw) / taper, 0, 1)[None, :]   # the shift: full at the edge, gone `taper` columns either way
    wS = np.clip((j - jw + 1) / (feather + 1), 0, 1)[None, :]
    B = np.where(np.isnan(O), Vs, np.where(np.isnan(Vs), O, wS * O + (1 - wS) * Vs))
    near = edge[:, None] & (j < jw + max(feather, taper))[None, :]   # (past the blend, B is Sentinel-3 where it saw, the fading fill where not)
    M[near] = B[near]
    return M
