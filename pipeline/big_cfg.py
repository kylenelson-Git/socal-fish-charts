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
def join_s3_edge(O, V, jw=S3_JW, feather=10, band=15, taper=40, rows=25, need=30):
    """Sentinel-3 (O) where it saw, the matched afternoon fill (V) where it didn't, both log10, without a seam at Sentinel-3's
    west edge (Kyle, Dec 12, 2026: "map seam near 120 W"). Before, the two met at a straight line there, so whatever level
    difference was left after the chart-wide match showed as a vertical band. In rows at the sector edge (Sentinel-3 has
    nothing west of column jw):
    - the fill is matched again locally: the median of Sentinel-3 minus the fill on spots both saw in the `band` columns just
      east of the edge, within `rows` rows (at least `need` spots, else no extra shift); that shift fades out over `taper`
      columns west of the edge, so the fill farther west is its own (chart-wide matched) reading
    - over the first `feather` columns east of the edge, the two are blended, Sentinel-3's weight rising from 1/(feather+1)
      (its sector-edge pixels count least) to full; where only one saw, that one
    Nothing is filled where neither saw; outside these columns, and in rows where Sentinel-3 has data west of jw, the result
    is the plain merge."""
    M = np.where(np.isnan(O), V, O)
    ny, nx = O.shape
    if jw <= 0 or jw >= nx: return M
    edge = np.all(np.isnan(O[:, :jw]), axis=1)
    if not edge.any(): return M
    d = O[:, jw:jw + band] - V[:, jw:jw + band]; off = np.zeros(ny)
    for i in np.nonzero(edge)[0]:
        a, b = max(0, i - rows), i + rows + 1; w = d[a:b][edge[a:b]]; w = w[~np.isnan(w)]
        if len(w) >= need: off[i] = np.median(w)
    j = np.arange(nx)
    Vs = V + off[:, None] * np.clip(1 - (jw - j) / taper, 0, 1)[None, :]
    wS = np.clip((j - jw + 1) / (feather + 1), 0, 1)[None, :]
    B = np.where(np.isnan(O), Vs, np.where(np.isnan(Vs), O, wS * O + (1 - wS) * Vs))
    near = edge[:, None] & (j < jw + feather)[None, :]
    M[near] = B[near]
    return M
