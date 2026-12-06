"""Which rock map is right more often: the app's own "rough bottom" shading, or the California Department of Fish and Wildlife's
hard/soft map (ds3091)? The judge: NOAA's charted bottom samples (web/data/structure.json: rock vs sand and mud), which neither
map was made from. Gravel samples are left out (neither "rock" nor "sand").

App shading: the same NOAA depth tiles the app draws from (zoom 14, about 8 m), the same roughness (RMS off a plane through each
3x3), the same 3x3 smoothing and threshold (0.45 ft or 0.4% of the depth, whichever is more, down to 700 ft).
CDFW: the 10 m GeoTIFF from ds3091.zip, read with pipeline/rock.py's reader.
A sample counts as "rock" for a map when the map marks rock within R metres of it (charted positions aren't exact).

    python3 tools/rock_test.py /path/to/ds3091.tif
"""
import io, json, math, sys, urllib.parse, urllib.request, pathlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); import rock
TIF = sys.argv[1]
S = json.load(open(ROOT / "web/data/structure.json"))["items"]
samples = [(r[1], r[2], r[0], r[5]) for r in S if r[0] in ("b-rock", "b-sand", "b-mud")]
T = rock.Tiles(TIF)
def cdfw_window(la, lo, R):
    x, y = rock.albers(la, lo); c, r = int((x - rock.X0) / 10), int((rock.Y0 - y) / 10); k = int(math.ceil(R / 10))
    if not (k <= r < T.H - k and k <= c < T.W - k): return None
    return T.region(r - k, r + k + 1, c - k, c + k + 1)
# ---- the app's depth tiles (web/depth.js tileUrl), zoom 14 ----
Z, N, PAD, SCALE, FT = 14, 256, 1, 4, 3.28084; M = N + 2 * PAD; NODATA = -32768
BASE = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage"
RR = urllib.parse.quote(json.dumps({"rasterFunction": "Arithmetic", "rasterFunctionArguments": {"Raster": "$$", "Raster2": SCALE, "Operation": 3}, "outputPixelType": "S16"}, separators=(",", ":")))
def tile_url(z, x, y):
    W = 2 * math.pi * 6378137; ts = W / 2 ** z; px = ts / N; xmin = -W / 2 + x * ts - PAD * px; ymax = W / 2 - y * ts + PAD * px
    return (f"{BASE}?bbox={xmin:.2f},{ymax - ts - 2 * PAD * px:.2f},{xmin + ts + 2 * PAD * px:.2f},{ymax:.2f}&bboxSR=3857&imageSR=3857&size={M},{M}"
            f"&format=tiff&pixelType=S16&compression=LZ77&interpolation=RSP_BilinearInterpolation&noData={NODATA}&renderingRule={RR}&f=image")
def merc(la, lo, z):
    n = 2 ** z; x = (lo + 180) / 360 * n; y = (1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n; return x * 256, y * 256
def fetch(k):
    for _ in range(3):
        try:
            b = urllib.request.urlopen(tile_url(Z, *k), timeout=60).read(); a = np.array(Image.open(io.BytesIO(b))).astype(np.int32)
            if a.shape == (M, M): return k, a
        except Exception: pass
    return k, None
def roughness(g):   # web/depth.js roughness(), s = 1
    out = np.zeros((N, N), np.float32); z = g.astype(np.float64); bad = (g == NODATA) | (g >= 0)
    P = [z[1 + dy:1 + dy + N, 1 + dx:1 + dx + N] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]; B = np.zeros((N, N), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1): B |= bad[1 + dy:1 + dy + N, 1 + dx:1 + dx + N]
    m = sum(P) / 9; gx = (P[2] + P[5] + P[8] - P[0] - P[3] - P[6]) / 6; gy = (P[6] + P[7] + P[8] - P[0] - P[1] - P[2]) / 6
    ss = sum((P[k] - m - gx * (k % 3 - 1) - gy * (k // 3 - 1)) ** 2 for k in range(9))
    out = np.sqrt(ss / 9) / SCALE * FT; out[B] = 0; return out.astype(np.float32)
def shaded(g):   # app.js: 3x3 box mean of roughness, threshold max(.45, depth_ft * .004), depth <= 700 ft
    R = roughness(g); Rp = np.pad(R, 1, mode="edge"); Rs = sum(Rp[1 + dy:1 + dy + N, 1 + dx:1 + dx + N] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
    dft = -g[1:1 + N, 1:1 + N] / SCALE * FT; return (Rs >= np.maximum(.45, dft * .004)) & (dft <= 700) & (dft > 0)
def main():
    rows = []
    for la, lo, kind, info in samples:
        w = cdfw_window(la, lo, 60)
        if w is None or not ((w == 1) | (w == 2)).any(): continue    # outside the state's map
        rows.append({"la": la, "lo": lo, "rock": kind == "b-rock", "info": info, "w": w})
    print(f"{len(rows)} charted bottom samples inside the state's map ({sum(r['rock'] for r in rows)} rock, {sum(not r['rock'] for r in rows)} sand or mud)")
    keys = sorted({(int(merc(r['la'], r['lo'], Z)[0] // 256), int(merc(r['la'], r['lo'], Z)[1] // 256)) for r in rows})
    with ThreadPoolExecutor(6) as ex: tiles = dict(ex.map(fetch, keys))
    print(f"{len(keys)} depth tiles, {sum(v is None for v in tiles.values())} failed")
    SH = {k: shaded(v) for k, v in tiles.items() if v is not None}
    for R in (20, 40, 60):
        res = {"app": [], "cdfw": [], "either": []}
        for r in rows:
            x, y = merc(r["la"], r["lo"], Z); k = (int(x // 256), int(y // 256))
            if k not in SH: continue
            mpp = 156543.03392 * math.cos(math.radians(r["la"])) / 2 ** Z; kk = int(math.ceil(R / mpp)); px, py = int(x - k[0] * 256), int(y - k[1] * 256)
            a = SH[k][max(0, py - kk):py + kk + 1, max(0, px - kk):px + kk + 1].any()
            c = int(math.ceil(R / 10)); w = r["w"]; mid = w.shape[0] // 2; b = (w[mid - c:mid + c + 1, mid - c:mid + c + 1] == 1).any()
            for nm, v in (("app", a), ("cdfw", b), ("either", a or b)): res[nm].append((r["rock"], v))
        print(f"\nwithin {R} m of the charted position:")
        for nm, v in res.items():
            v = np.array(v); rk = v[:, 0]; said = v[:, 1]
            hit = said[rk].mean(); fa = said[~rk].mean(); bal = (hit + 1 - fa) / 2
            print(f"  {nm:7s} finds rock at {100 * hit:3.0f}% of rock samples, says rock at {100 * fa:3.0f}% of sand/mud samples -> balanced accuracy {100 * bal:.0f}% (n {len(v)})")
if __name__ == "__main__":
    main()
