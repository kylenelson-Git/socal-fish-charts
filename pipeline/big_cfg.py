"""Shared settings for the chart: Newport and Catalina south to Isla San Martín, out to Tanner and Cortes Banks."""
import math, numpy as np
LON0, LAT0, LON1, LAT1, RES = -119.60, 30.30, -115.80, 33.62, 0.01   # Tanner and Cortes to the coast, Newport south to San Martín Island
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
