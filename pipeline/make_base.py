"""Builds the static base layers for the chart's grid (big_cfg.py) from NOAA NCEI's DEM Global Mosaic.
Run once whenever the chart's box changes; the outputs are committed.

  b_sea.npy    water cells (bool, NY x NX, south row first)
  b_depth.npy  depth in meters, positive down, 0 on land
  b_ds.npy     nautical miles to the nearest shore (islands included)
  b_dmain.npy  km to the mainland shore
  b_U.npy      km along the mainland shore, from the chart's north edge, of the nearest shore point
  b_base.json  bbox, nx, ny, land (mainland outline closed along the chart edge), rings (islands and bays),
               contFm (fathom lines) and contM (meter lines) as [lon, lat] polylines

Usage: python3 make_base.py [--compare DIR]    (--compare: report agreement with older layers in DIR)
"""
import io, json, math, os, sys, urllib.request
import polite; polite.install()   # Dec 13, 2026: our user agent with the contact on every NOAA request, one at a time per host
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, label, gaussian_filter
from scipy.spatial import cKDTree
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from big_cfg import LON0, LAT0, LON1, LAT1, RES, NX, NY, lons, lats

FINE = 0.0025; K = int(round(RES / FINE))          # 4 fine pixels per grid step
DEM = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage"
KYKM = 110.95; KXKM = 111.32 * math.cos(math.radians((LAT0 + LAT1) / 2))


def fetch_dem():
    """Elevation (m) on a 0.0025-degree grid whose pixel centers include every chart grid point; row 0 = south."""
    cache = f"dem_{LON0}_{LAT0}_{LON1}_{LAT1}.npy"
    if os.path.exists(cache): return np.load(cache)
    nx = int(round((LON1 - LON0) / FINE)) + 1; ny = int(round((LAT1 - LAT0) / FINE)) + 1; h = FINE / 2
    rows = []
    for k in range(0, ny, 400):   # strips keep each request small
        y0 = LAT0 + k * FINE; n = min(400, ny - k)
        url = (f"{DEM}?bbox={LON0 - h},{y0 - h},{LON1 + h},{y0 + (n - 1) * FINE + h}&bboxSR=4326&imageSR=4326&size={nx},{n}"
               f"&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&noData=-99999&f=image")
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=300) as r: a = np.array(Image.open(io.BytesIO(r.read())), dtype=float)
                break
            except Exception as e:  # noqa: BLE001
                if attempt == 2: raise
                print("retry", e)
        rows.append(a[::-1])       # images come north row first
        print(f"DEM rows {k}..{k + n - 1} of {ny}: {a.shape}")
    z = np.concatenate(rows, 0); z[z < -20000] = np.nan
    np.save(cache, z); return z


def rdp(pts, eps):
    """Ramer-Douglas-Peucker; closed rings are split at their farthest point first."""
    if len(pts) < 3: return pts
    P = np.array(pts, dtype=float); a, b = P[0], P[-1]; d = b - a; n = math.hypot(*d)
    if n < 1e-12:   # closed ring
        i = int(np.argmax(np.hypot(*(P - a).T)))
        return rdp(pts[:i + 1], eps)[:-1] + rdp(pts[i:], eps) if i > 0 else pts
    dist = np.abs(d[0] * (P[:, 1] - a[1]) - d[1] * (P[:, 0] - a[0])) / n; i = int(np.argmax(dist))
    if dist[i] > eps: return rdp(pts[:i + 1], eps)[:-1] + rdp(pts[i:], eps)
    return [pts[0], pts[-1]]


def main():
    z = fetch_dem(); fy, fx = z.shape
    flon = LON0 + np.arange(fx) * FINE; flat = LAT0 + np.arange(fy) * FINE
    land_f = np.nan_to_num(z, nan=1.0) >= 0
    # mainland = the biggest connected piece of land (California and Baja together)
    lab, n = label(land_f, structure=np.ones((3, 3))); sizes = np.bincount(lab.ravel()); sizes[0] = 0
    main_f = lab == int(np.argmax(sizes))
    print(f"fine grid {fy}x{fx}, land {land_f.mean():.1%}, mainland {main_f.mean():.1%}, {n} land pieces")
    # chart grid: a cell is water when most of the 4x4 fine pixels around its center are water
    pad = K // 2; W = np.pad(~land_f, pad, mode="edge").astype(float)
    frac = np.zeros((NY, NX))
    for dy in range(-pad, pad):
        for dx in range(-pad, pad): frac += W[pad + dy: pad + dy + NY * K: K, pad + dx: pad + dx + NX * K: K][:NY, :NX]
    frac /= K * K; sea = frac >= 0.5
    zc = z[::K, ::K][:NY, :NX]
    depth = np.where(sea, np.clip(-np.nan_to_num(zc, nan=0.0), 0, None), 0.0)
    depth[sea & (depth < 1)] = 1.0
    # distances in km (the fine grid's pixels are FINE degrees tall and wide)
    ds_f = distance_transform_edt(~land_f, sampling=(FINE * KYKM, FINE * KXKM))
    dm_f = distance_transform_edt(~main_f, sampling=(FINE * KYKM, FINE * KXKM))
    ds = ds_f[::K, ::K][:NY, :NX] / 1.852; dmain = dm_f[::K, ::K][:NY, :NX]   # ds in nm, dmain in km (as the model expects)
    # along-shore coordinate: trace the mainland's water edge from the chart's north edge southward
    fig, ax = plt.subplots(); cs = ax.contour(flon, flat, main_f.astype(float), levels=[0.5]); plt.close(fig)
    segs = [p for p in cs.allsegs[0] if len(p) > 50]
    coast = max(segs, key=len)
    inside = (coast[:, 1] <= LAT1 - FINE) & (coast[:, 1] >= LAT0 + FINE) & (coast[:, 0] <= LON1 - FINE) & (coast[:, 0] >= LON0 + FINE)
    coast = coast[inside]
    if coast[0, 1] < coast[-1, 1]: coast = coast[::-1]      # north first
    coast = np.array(rdp([list(map(float, q)) for q in coast], 0.006))   # follow the shore's trend, not every rock and cove
    seg = np.hypot(np.diff(coast[:, 1]) * KYKM, np.diff(coast[:, 0]) * KXKM); cum = np.r_[0, np.cumsum(seg)]
    tree = cKDTree(np.c_[coast[:, 1] * KYKM, coast[:, 0] * KXKM])
    LAT, LON = np.meshgrid(lats, lons, indexing="ij")
    _, idx = tree.query(np.c_[LAT.ravel() * KYKM, LON.ravel() * KXKM]); U = cum[idx].reshape(NY, NX)
    print(f"mainland shore {cum[-1]:.0f} km from {coast[0][::-1]} to {coast[-1][::-1]}")
    # outlines for the page: land filled even-odd (mainland closed along the chart edge, islands and bays as rings)
    Lp = np.pad(land_f.astype(float), 1, constant_values=0)
    plon = np.r_[flon[0] - FINE, flon, flon[-1] + FINE]; plat = np.r_[flat[0] - FINE, flat, flat[-1] + FINE]
    fig, ax = plt.subplots(); cs = ax.contour(plon, plat, gaussian_filter(Lp, 0.6), levels=[0.5]); plt.close(fig)
    rings = []
    for p in cs.allsegs[0]:
        if len(p) < 8: continue
        p = np.c_[np.clip(p[:, 0], LON0, LON1), np.clip(p[:, 1], LAT0, LAT1)]
        r = rdp([[round(float(x), 4), round(float(y), 4)] for x, y in p], 0.0012)
        if len(r) >= 4: rings.append(r)
    rings.sort(key=len, reverse=True); land = rings[0]; rings = rings[1:]
    # depth lines from the fine grid, lightly smoothed
    zs = gaussian_filter(np.where(land_f, 5.0, np.nan_to_num(z, nan=5.0)), 1.2)
    def lines(levels_m, labels):
        fig, ax = plt.subplots(); cs = ax.contour(flon, flat, -zs, levels=levels_m); plt.close(fig); out = []
        for lv, lb, segs in zip(levels_m, labels, cs.allsegs):
            km = lambda q: float(np.hypot(np.diff(q[:, 0]) * KXKM, np.diff(q[:, 1]) * KYKM).sum())
            ls = [rdp([[round(float(x), 4), round(float(y), 4)] for x, y in q], 0.003) for q in segs if len(q) >= 6 and km(q) >= 4]
            out.append({"label": lb, "lines": [l for l in ls if len(l) >= 3]})
        return out
    fm = [25, 50, 100, 200, 300, 400, 500, 750, 1000]; mm = [50, 100, 200, 400, 600, 800, 1000, 1500]
    contFm = lines([f * 1.8288 for f in fm], fm); contM = lines(mm, mm)
    np.save("b_sea.npy", sea); np.save("b_depth.npy", depth); np.save("b_ds.npy", ds); np.save("b_dmain.npy", dmain); np.save("b_U.npy", U)
    json.dump({"bbox": [LON0, LAT0, LON1, LAT1], "nx": NX, "ny": NY, "land": land, "rings": rings, "contFm": contFm, "contM": contM}, open("b_base.json", "w"), separators=(",", ":"))
    print(f"grid {NY}x{NX}: water {sea.mean():.1%}; land outline {len(land)} pts, {len(rings)} rings; "
          f"fathom lines {sum(len(c['lines']) for c in contFm)}, meter lines {sum(len(c['lines']) for c in contM)}")
    if "--compare" in sys.argv: compare(sys.argv[sys.argv.index("--compare") + 1], sea, depth, ds, dmain, U)


def compare(d, sea, depth, ds, dmain, U):
    o = {k: np.load(os.path.join(d, f"b_{k}.npy")) for k in ("sea", "depth", "ds", "dmain", "U")}
    ob = json.load(open(os.path.join(d, "b_base.json")))["bbox"]
    i0 = int(round((ob[1] - LAT0) / RES)); j0 = int(round((ob[0] - LON0) / RES)); ny, nx = o["sea"].shape
    win = (slice(i0, i0 + ny), slice(j0, j0 + nx)); s2 = sea[win]
    both = s2 & o["sea"]
    print(f"overlap {ny}x{nx}: water agrees on {(s2 == o['sea']).mean():.2%} of cells")
    for k, a in (("depth", depth), ("ds", ds), ("dmain", dmain), ("U", U)):
        x, y = a[win][both], o[k][both]
        near = both & (o["dmain"] < 15) if k == "U" else both
        x2, y2 = a[win][near], o[k][near]
        print(f"  {k:6s} median |diff| {np.median(np.abs(x2 - y2)):.2f}, corr {np.corrcoef(x2, y2)[0, 1]:.3f}{' (within 15 km of the mainland)' if k == 'U' else ''}")


if __name__ == "__main__":
    main()
