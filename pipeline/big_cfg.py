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
