"""This season's kelp canopy from Sentinel-2, for the app's Bottom type layer (web/tiles/kelp, web/data/kelp.json).

CDFW's aerial kelp surveys stopped in 2016 and NOAA's chart kelp is older still, so the app finds the canopy itself in free
Sentinel-2 images (ESA's Copernicus program; 10 m pixels, a pass every few days), read straight from the public copy on AWS
(Element 84 Earth Search STAC + the sentinel-cogs bucket), a few pieces of each image at a time. No GDAL needed.

How: for each Sentinel-2 grid square along this coast, the clearest scenes of the last ~120 days (up to 8; kelp canopy thins in
winter, so a season's worth of looks finds the beds). In each, a 20 m
pixel counts as kelp canopy when it's clear (the scene's own cloud and shadow classes) and its near-infrared clearly beats its
red (NDVI over 0.1 with NIR reflectance over 1.5%: floating kelp reflects near-infrared, water doesn't), but only in water
6.5-150 ft deep by NOAA's depth mosaic (where giant kelp grows; it also keeps out land, the surf line and harbors). A pixel is
kept when kelp showed in at least 2 clear looks and at least a quarter of them, which drops boats, foam and one-off noise.
The tile's value is that share (255 = kelp every clear look).

Output: web/tiles/kelp/14/{x}/{y}.png (gray = share of clear looks with kelp, alpha = kelp or not; zoom 14 only, the app enlarges it) and web/data/kelp.json (the tile list,
the scenes and their dates). Enclosed harbors and bays are left out (eelgrass and mud there read like kelp).
Run: python3 pipeline/kelp.py [--days 120] [--max-scenes 8] [--only 11SMS,...]
The daily workflow rebuilds it once a week (a cache keyed by the week) and keeps last week's copy if a rebuild fails.
"""
import argparse, datetime as dt, io, json, math, os, struct, sys, time, urllib.parse, urllib.request, zlib
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import ndimage
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT_T = os.path.join(ROOT, "web", "tiles", "kelp"); OUT_J = os.path.join(ROOT, "web", "data", "kelp.json")
STAC = "https://earth-search.aws.element84.com/v1/search"
NOAA = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage"
BOX = (-120.55, 30.3, -116.6, 34.5)          # lon0, lat0, lon1, lat1: the chart's waters, Point Conception and San Miguel (v0.18.1) to Isla San Martín
APP = (-120.8, 29.9, -115.4, 34.6)            # the chart's part of the map (CFG.home in web/app.js, widened), lon0, lat0, lon1, lat1
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
DMIN, DMAX = 2.0, 45.0                        # meters of water where giant kelp canopy shows up (about 6.5 to 150 ft)
OCEAN_M = 150                                 # the open sea: water at least this deep (the Salton Sea and other basins aren't)
MAX_KM2 = 220                                 # more canopy than this means something's wrong: keep last week's (was 120 before the
                                              # Santa Barbara Channel and the northern islands, which hold much of the Bight's kelp, came in)
# enclosed harbors and bays, left out: eelgrass, algae and mud seen through shallow, clear water there read like kelp
# (the same boxes as the app's harbor list, pipeline/rock.py APP_BOXES: south, west, north, east)
HARBORS = [[33.955, -118.462, 33.990, -118.428], [33.838, -118.400, 33.852, -118.388], [33.710, -118.290, 33.790, -118.135], [33.715, -118.125, 33.770, -118.045],
           [33.593, -117.940, 33.660, -117.865], [33.455, -117.708, 33.466, -117.688], [33.200, -117.403, 33.218, -117.385], [33.136, -117.342, 33.150, -117.300],
           [32.757, -117.252, 32.800, -117.200], [32.590, -117.238, 32.738, -117.085], [31.840, -116.640, 31.870, -116.605],
           [32.738, -117.250, 32.757, -117.190], [32.540, -117.160, 32.590, -117.080],   # plus the San Diego River channel and the south end of San Diego Bay
           [32.675, -117.246, 32.740, -117.236],   # and the bay side of Point Loma at the entrance (eelgrass flats by Ballast Point)
           [30.355, -115.995, 30.530, -115.880],   # and Bahía San Quintín (Baja's big eelgrass lagoon)
           # v0.18.1, up the coast: Santa Barbara, Ventura, Channel Islands and Port Hueneme harbors (checked against NOAA's charted
           # docks and jetties), and Mugu Lagoon (eelgrass)
           [34.398, -119.700, 34.412, -119.684], [34.236, -119.274, 34.262, -119.252], [34.152, -119.236, 34.186, -119.214],
           [34.140, -119.218, 34.158, -119.198], [34.088, -119.108, 34.112, -119.040]]
Z = 14


def http(url, data=None, headers=None, a=None, n=None, tries=4, timeout=120):
    h = {**UA, **(headers or {})}
    if a is not None: h["Range"] = f"bytes={a}-{a + n - 1}"
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            if k == tries - 1: raise
            time.sleep(2 * (k + 1))


# ---------- a minimal Cloud-Optimized GeoTIFF reader (little-endian, deflate, predictor 1 or 2, 8 or 16 bit) ----------
TT = {1: ("B", 1), 2: ("c", 1), 3: ("H", 2), 4: ("I", 4), 16: ("Q", 8)}


class COG:
    def __init__(self, url):
        self.url, self.head = url, http(url, a=0, n=1 << 16)
        if self.head[:2] != b"II": raise ValueError("not a little-endian TIFF")
        self.big = struct.unpack("<H", self.head[2:4])[0] == 43
        off = struct.unpack("<Q", self.head[8:16])[0] if self.big else struct.unpack("<I", self.head[4:8])[0]
        self.ifds = []
        while off:
            t, off = self._ifd(off); self.ifds.append(t)

    def _b(self, a, n): return self.head[a:a + n] if a + n <= len(self.head) else http(self.url, a=a, n=n)

    def _ifd(self, off):
        if self.big: n = struct.unpack("<Q", self._b(off, 8))[0]; es, base, cf, vs = 20, off + 8, "<Q", 8
        else: n = struct.unpack("<H", self._b(off, 2))[0]; es, base, cf, vs = 12, off + 2, "<I", 4
        raw, tags = self._b(base, n * es + vs), {}
        for i in range(n):
            e = raw[i * es:(i + 1) * es]; tag, typ = struct.unpack("<HH", e[:4]); cnt = struct.unpack(cf, e[4:4 + vs])[0]
            f, sz = TT.get(typ, ("B", 1)); tot = cnt * sz; vb = e[4 + vs:]
            data = vb[:tot] if tot <= vs else self._b(struct.unpack(cf, vb)[0], tot)
            tags[tag] = struct.unpack("<" + f * cnt, data) if typ in TT else data
        return tags, struct.unpack(cf, raw[n * es:n * es + vs])[0]

    def lv(self, i):
        t = self.ifds[i]
        return {"w": t[256][0], "h": t[257][0], "tw": t[322][0], "th": t[323][0], "offs": t[324], "cnts": t[325], "comp": t[259][0], "pred": t.get(317, (1,))[0], "bits": t[258][0]}

    def tile(self, i, tx, ty):
        L = self.lv(i); k = ty * ((L["w"] + L["tw"] - 1) // L["tw"]) + tx; dt_ = np.uint16 if L["bits"] == 16 else np.uint8
        if L["cnts"][k] == 0: return np.zeros((L["th"], L["tw"]), dt_)
        b = http(self.url, a=L["offs"][k], n=L["cnts"][k])
        a = np.frombuffer(zlib.decompress(b) if L["comp"] in (8, 32946) else b, dt_).reshape(L["th"], L["tw"]).copy()
        return np.cumsum(a, axis=1, dtype=dt_) if L["pred"] == 2 else a


# ---------- coordinates ----------
def ll2utm(lat, lon, zone=11):
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f); ep2 = e2 / (1 - e2); k0 = 0.9996
    la, lo, l0 = np.radians(lat), np.radians(lon), np.radians(-183 + 6 * zone)
    N = a / np.sqrt(1 - e2 * np.sin(la) ** 2); T = np.tan(la) ** 2; C = ep2 * np.cos(la) ** 2; A = np.cos(la) * (lo - l0)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * la - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * np.sin(2 * la)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * np.sin(4 * la) - (35 * e2 ** 3 / 3072) * np.sin(6 * la))
    E = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T ** 2 + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000.0
    Nn = k0 * (M + N * np.tan(la) * (A ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * A ** 4 / 24 + (61 - 58 * T + T ** 2 + 600 * C - 330 * ep2) * A ** 6 / 720))
    return E, Nn


def tile_ll(x, y, z):   # north-west corner of a Web Mercator tile
    n = 2 ** z; return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), x / n * 360 - 180


# ---------- per grid square ----------
def scenes(days, max_scenes, only, end=None):
    end = end or dt.datetime.now(dt.timezone.utc); start = end - dt.timedelta(days=days); feats, token = [], None
    while True:
        body = {"collections": ["sentinel-2-l2a"], "bbox": list(BOX), "datetime": f"{start:%Y-%m-%dT%H:%M:%SZ}/{end:%Y-%m-%dT%H:%M:%SZ}",
                "query": {"eo:cloud_cover": {"lt": 25}}, "limit": 200}
        if token: body["next"] = token
        d = json.loads(http(STAC, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}))
        feats += d.get("features", [])
        nxt = next((l for l in d.get("links", []) if l.get("rel") == "next"), None)
        if not nxt or not d.get("features"): break
        token = (nxt.get("body") or {}).get("next")
        if not token: break
    by = {}
    for f in feats:
        p = f["properties"]
        if p.get("mgrs:utm_zone") not in (10, 11): continue   # 10: San Miguel and Point Conception, west of 120 W (v0.18.1)
        sq = f"{p['mgrs:utm_zone']}{p['mgrs:latitude_band']}{p['mgrs:grid_square']}"
        if only and sq not in only: continue
        by.setdefault(sq, []).append(f)
    for sq in by:   # clearest first; among equals, newest
        by[sq].sort(key=lambda f: (round(f["properties"]["eo:cloud_cover"], 1), -dt.datetime.fromisoformat(f["properties"]["datetime"].replace("Z", "+00:00")).timestamp()))
        seen, keep = set(), []
        for f in by[sq]:
            day = f["properties"]["datetime"][:10]
            if day in seen: continue   # two copies of one pass (reprocessed): keep the clearer
            seen.add(day); keep.append(f)
        by[sq] = keep[:max_scenes]
    return by


def depth_mask(transform, size, zone=11):
    """NOAA's depth mosaic over one grid square at 40 m (in the square's own UTM zone), as a 20 m candidate mask: water DMIN..DMAX deep."""
    x0, y1 = transform[2], transform[5]; ext = size * transform[0]; px = 2745
    rr = json.dumps({"rasterFunction": "Arithmetic", "rasterFunctionArguments": {"Raster": "$$", "Raster2": 4, "Operation": 3}, "outputPixelType": "S16"})
    q = {"bbox": f"{x0},{y1 - ext},{x0 + ext},{y1}", "bboxSR": 32600 + zone, "imageSR": 32600 + zone, "size": f"{px},{px}", "format": "tiff", "pixelType": "S16",
         "compression": "LZ77", "interpolation": "RSP_BilinearInterpolation", "noData": -32768, "renderingRule": rr, "f": "image"}   # quarter meters, like the app's tiles
    im = Image.open(io.BytesIO(http(NOAA + "?" + urllib.parse.urlencode(q), timeout=300)))
    z = np.array(im).astype(np.float32)
    cand = (z <= -DMIN * 4) & (z >= -DMAX * 4) & (z > -32768)
    # only the ocean: water joined to deep sea inside this square. Land below sea level (the Coachella and Imperial valleys,
    # the Salton Sea) has negative heights in the mosaic too, and its farms and golf courses look just like kelp.
    lab, _ = ndimage.label((z < 0) & (z > -32768))
    deep = np.unique(lab[(z <= -OCEAN_M * 4) & (z > -32768)]); deep = deep[deep > 0]
    cand &= np.isin(lab, deep)
    E = x0 + (np.arange(px) + .5) * 40; N = y1 - (np.arange(px) + .5) * 40
    for s_, w_, n_, e_ in HARBORS:   # out with the harbors (box corners to UTM; the boxes are small, so straight edges are fine)
        (ea, na), (eb, nb) = [ll2utm(np.array(la), np.array(lo), zone) for la, lo in ((s_, w_), (n_, e_))]
        xi = (E >= min(ea, eb)) & (E <= max(ea, eb)); yi = (N >= min(na, nb)) & (N <= max(na, nb))
        cand[np.ix_(yi, xi)] = False
    return np.repeat(np.repeat(cand, 2, axis=0), 2, axis=1)[:size // 2 * 2, :size // 2 * 2]   # 40 m to 20 m


def one_square(sq, feats):
    f0 = feats[0]; scl0 = f0["assets"]["scl"]; tr = scl0["proj:transform"]; n20 = scl0["proj:shape"][0]; zone = int(sq[:2])
    cand = depth_mask(tr, n20, zone)
    if not cand.any(): return None
    nv = np.zeros((n20, n20), np.uint8); nk = np.zeros((n20, n20), np.uint8); used = []
    TS = 512
    blocks = [(bx, by) for by in range(0, n20, TS) for bx in range(0, n20, TS) if cand[by:by + TS, bx:bx + TS].any()]
    for f in feats:
        try:
            red, nir, scl = COG(f["assets"]["red"]["href"]), COG(f["assets"]["nir"]["href"]), COG(f["assets"]["scl"]["href"])
            Lr, Ls = red.lv(1), scl.lv(0)
            assert Lr["w"] == n20 and Ls["w"] == n20 and Lr["tw"] == TS and Ls["tw"] == TS, "unexpected layout"
            for bx, by in blocks:
                tx, ty = bx // TS, by // TS
                r = red.tile(1, tx, ty).astype(np.float32) / 1e4; n = nir.tile(1, tx, ty).astype(np.float32) / 1e4; s = scl.tile(0, tx, ty)
                h, w = min(TS, n20 - by), min(TS, n20 - bx); r, n, s = r[:h, :w], n[:h, :w], s[:h, :w]
                c = cand[by:by + h, bx:bx + w]
                ok = c & np.isin(s, (2, 4, 5, 6, 7)) & (n > 0)          # clear (no cloud, shadow, cirrus or bad data) and in kelp depths
                kelp = ok & (n > 0.015) & ((n - r) > 0.1 * (n + r))      # NDVI over 0.1, NIR over 1.5%
                nv[by:by + h, bx:bx + w] += ok; nk[by:by + h, bx:bx + w] += kelp
            used.append(f["properties"]["datetime"][:10])
        except Exception as e:  # noqa: BLE001
            print(f"  {sq} {f['id']}: skipped ({type(e).__name__}: {str(e)[:80]})", flush=True)
    if len(used) * 2 < len(feats):   # most of the looks failed to load: fail the run, so last week's kelp stays up
        raise RuntimeError(f"{sq}: only {len(used)} of {len(feats)} scenes could be read")
    keep = (nk >= 2) & (nk * 4 >= nv) & (nv > 0)
    share = np.where(keep, np.minimum(255, (nk.astype(np.float32) / np.maximum(nv, 1)) * 255 + .5), 0).astype(np.uint8)
    print(f"  {sq}: {len(used)} scenes ({', '.join(sorted(used))}), {int(keep.sum())} kelp pixels ({keep.sum() * 400 / 1e6:.2f} km²)", flush=True)
    return {"tr": tr, "n": n20, "share": share, "days": used, "zone": zone}


def tiles_from(results):
    """Zoom-14 tiles: each pixel takes the highest kelp share among the grid squares that cover it."""
    out = {}
    for r in results:
        ys, xs = np.nonzero(r["share"])
        if not len(xs): continue
        tr = r["tr"]; E = tr[2] + (xs + .5) * 20; N = tr[5] - (ys + .5) * 20
        # the kelp pixels' tiles: invert UTM roughly by bounding lat/lon from the square's corners, then test each tile
        lat0, lat1, lon0, lon1 = 90, -90, 180, -180
        for e, nn in ((E.min(), N.min()), (E.min(), N.max()), (E.max(), N.min()), (E.max(), N.max())):
            la, lo = utm2ll(e, nn, r["zone"]); lat0, lat1, lon0, lon1 = min(lat0, la), max(lat1, la), min(lon0, lo), max(lon1, lo)
        n = 2 ** Z
        tx0, tx1 = int((lon0 + 180) / 360 * n), int((lon1 + 180) / 360 * n)
        ty0 = int((1 - math.log(math.tan(math.radians(lat1)) + 1 / math.cos(math.radians(lat1))) / math.pi) / 2 * n)
        ty1 = int((1 - math.log(math.tan(math.radians(lat0)) + 1 / math.cos(math.radians(lat0))) / math.pi) / 2 * n)
        for tx in range(tx0, tx1 + 1):
            for ty in range(ty0, ty1 + 1):
                la0, lo0 = tile_ll(tx, ty, Z); la1, lo1 = tile_ll(tx + 1, ty + 1, Z)
                j = (np.arange(256) + .5) / 256; lons = lo0 + (lo1 - lo0) * j
                yy = ty + j; lats = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * yy / n))))
                LO, LA = np.meshgrid(lons, lats); Eg, Ng = ll2utm(LA, LO, r["zone"])
                cx = ((Eg - tr[2]) / 20).astype(np.int64); cy = ((tr[5] - Ng) / 20).astype(np.int64)
                inside = (cx >= 0) & (cy >= 0) & (cx < r["n"]) & (cy < r["n"])
                v = np.zeros((256, 256), np.uint8); v[inside] = r["share"][cy[inside], cx[inside]]
                if v.any(): out[(tx, ty)] = np.maximum(out.get((tx, ty), v), v)
    return out


def utm2ll(E, N, zone=11):
    a, f = 6378137.0, 1 / 298.257223563; e2 = f * (2 - f); ep2 = e2 / (1 - e2); k0 = 0.9996; e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    M = N / k0; mu = M / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    p = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu) + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
    N1 = a / math.sqrt(1 - e2 * math.sin(p) ** 2); T1 = math.tan(p) ** 2; C1 = ep2 * math.cos(p) ** 2; R1 = a * (1 - e2) / (1 - e2 * math.sin(p) ** 2) ** 1.5
    D = (E - 500000.0) / (N1 * k0)
    lat = p - (N1 * math.tan(p) / R1) * (D ** 2 / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 ** 2 - 9 * ep2) * D ** 4 / 24 + (61 + 90 * T1 + 298 * C1 + 45 * T1 ** 2 - 252 * ep2 - 3 * C1 ** 2) * D ** 6 / 720)
    lon = (D - (1 + 2 * T1 + C1) * D ** 3 / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1 ** 2 + 8 * ep2 + 24 * T1 ** 2) * D ** 5 / 120) / math.cos(p)
    return math.degrees(lat), -183 + 6 * zone + math.degrees(lon)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=120); ap.add_argument("--max-scenes", type=int, default=8)
    ap.add_argument("--only", default="")
    ap.add_argument("--end", default="", help="YYYY-MM-DD: look back from this day instead of today (for checking the finder on a past season)")
    ap.add_argument("--out", default="", help="write here instead of web/ (tiles/kelp and data/kelp.json under it)"); a = ap.parse_args()
    global OUT_T, OUT_J
    if a.out: OUT_T, OUT_J = os.path.join(a.out, "tiles", "kelp"), os.path.join(a.out, "data", "kelp.json"); os.makedirs(os.path.dirname(OUT_J), exist_ok=True)
    only = set(s for s in a.only.split(",") if s)
    end = dt.datetime.strptime(a.end, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc) if a.end else None
    by = scenes(a.days, a.max_scenes, only, end)
    print("grid squares:", {k: len(v) for k, v in sorted(by.items())}, flush=True)
    if not by: raise SystemExit("no clear Sentinel-2 scenes found: keeping what's there")
    results, days = [], set()
    with ThreadPoolExecutor(max_workers=3) as ex:   # three grid squares at a time (it's mostly waiting on downloads)
        for r in ex.map(lambda kv: one_square(*kv), sorted(by.items())):
            if r: results.append(r); days |= set(r["days"])
    tiles = tiles_from(results)
    def inside(tx, ty):   # the app's map only (the grid squares reach well past it)
        la0, lo0 = tile_ll(tx, ty, Z); la1, lo1 = tile_ll(tx + 1, ty + 1, Z)
        return APP[1] <= (la0 + la1) / 2 <= APP[3] and APP[0] <= (lo0 + lo1) / 2 <= APP[2]
    tiles = {k: v for k, v in tiles.items() if inside(*k)}
    if not tiles: raise SystemExit("no kelp found: keeping what's there")
    km2 = sum(int((v > 0).sum()) * (156543.034 * math.cos(math.radians(tile_ll(tx, ty, Z)[0])) / 2 ** Z) ** 2 for (tx, ty), v in tiles.items()) / 1e6
    print(f"kelp canopy: about {km2:.1f} km²", flush=True)
    if km2 > MAX_KM2: raise SystemExit(f"{km2:.0f} km² of kelp is more than SoCal ever has: something's off, keeping what's there")
    tdir = os.path.join(OUT_T, str(Z)); os.makedirs(tdir, exist_ok=True)
    for root, _, files in os.walk(tdir):   # replace last run's tiles
        for f in files: os.remove(os.path.join(root, f))
    for (tx, ty), v in tiles.items():
        os.makedirs(os.path.join(tdir, str(tx)), exist_ok=True)
        # gray = the share of clear looks that saw kelp (0-255), alpha = kelp here or not (so the app's outline stays crisp)
        Image.fromarray(np.dstack([v, np.where(v > 0, 255, 0).astype(np.uint8)]), "LA").save(os.path.join(tdir, str(tx), f"{ty}.png"), optimize=True)
    d = sorted(days)
    json.dump({"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "z": Z, "from": d[0] if d else None, "to": d[-1] if d else None,
               "scenes": len(d), "squares": sorted(by), "tiles": sorted([list(k) for k in tiles]),
               "source": "Contains modified Copernicus Sentinel data (ESA), Sentinel-2 L2A via Element 84 Earth Search on AWS; depth: NOAA NCEI",
               "method": "NDVI > 0.1 and NIR > 1.5% in 6.5-150 ft of water, in at least 2 clear looks and a quarter of them"},
              open(OUT_J, "w"), separators=(",", ":"))
    print(f"kelp: {len(tiles)} tiles, {d[0] if d else '-'} to {d[-1] if d else '-'}", flush=True)


if __name__ == "__main__":
    main()
