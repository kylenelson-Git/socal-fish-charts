"""Sharper depths near shore: the USGS 1 m Southern California model blended with NOAA's depth mosaic, as the app's own depth
tiles for zoom 14 and 15 (the app enlarges zoom 15 for closer views). U.S. waters out to about 400 ft, Point Conception's
side of the map's bounds to the border.

Why a blend: a test on Dec 6, 2026 (Point Loma, La Jolla, Farnsworth Bank, the 9 Mile Bank) found the USGS model far sharper
where it was surveyed (airborne laser near shore, multibeam sonar farther out: real reef, ledges and pinnacles), but a smooth
fill where nobody surveyed (inside the Point Loma kelp bed), and smoother than NOAA's mosaic on some offshore banks (the 9 Mile
Bank). So each spot takes whichever model has more fine detail there, with a gradual hand-off (about 40 m), and NOAA's
mosaic wherever the USGS model has no data (Mexico). Where a tile borders one that isn't built (deeper water, Mexico), the blend
fades to NOAA's mosaic at the edge, so it meets the NOAA tiles the app uses there without a step.

Two of the models in NOAA's mosaic count from high water (Ventura to Palos Verdes and the northern islands), so NOAA's side is
brought to low water before the blend, exactly as the app does with NOAA's own tiles; and at three spots where the USGS model is
wrong the blend is NOAA's alone. Both lists, with the evidence, are in depth_places.json (Dec 24, 2026). --fix builds again only
the squares those touch, and marks them in usgs.json (a fifth number), which gives them a new address in the app.

Source: USGS CoNED Topobathymetric Model for the Southern Coast of California and the Channel Islands, 1930-2014 (1 m, NAVD88;
doi:10.5066/P9UZIYI8), read in pieces straight from NOAA's public copy (Digital Coast, dataset 8658, on AWS): about 140 GB in
all, and only the parts under the tiles are read. NOAA's side is the same depth mosaic the app uses everywhere else.

Output: web/tiles/usgs/{14,15}/{x}/{y}.bin and web/data/usgs.json (which tiles exist). A tile is the app's depth grid for
that map tile, 258 x 258 (one extra sample on each side, as NOAA's tiles come), elevation in quarter meters as 16-bit integers
(-32768 = no data), stored as the 4 bytes "SFD1" and then a zlib stream of the grid as differences (each sample minus the one to
its left; a row's first sample minus the first of the row above; 16-bit wrap-around). Land above 2 m is stored as 2 m: the app
only needs to know it's land, and it keeps the tiles small (about 10 KB each).

Run (resumable; about an hour on a 2-core machine):   python3 pipeline/usgs_depth.py [--workers 2] [--only x,y;x,y;...] [--limit N]
     after a change to depth_places.json (raise REV first):        python3 pipeline/usgs_depth.py --fix [--only x,y;x,y;...]
"""
import argparse, concurrent.futures as cf, datetime as dt, io, json, math, multiprocessing as mp, os, struct, sys, threading, time, urllib.parse, urllib.request, zlib
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
from collections import OrderedDict
import numpy as np
from scipy.ndimage import gaussian_filter, distance_transform_edt
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "web", "tiles", "usgs"); INDEX = os.path.join(ROOT, "web", "data", "usgs.json")
WORK = os.environ.get("SFC_USGS_WORK", "/tmp/usgs_depth")
TILES = json.load(open(os.path.join(HERE, "usgs_tiles.json")))
NOAA = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage"
R_EARTH = 6378137.0; WORLD = 2 * math.pi * R_EARTH
P16 = WORLD / 2 ** 16 / 256          # one zoom-16 pixel, in Web Mercator meters (about 2 m on the ground here)
MARG = 48                             # canvas margin in zoom-16 pixels: room for the filters and the one-sample pad
CAN = 1024 + 2 * MARG                 # canvas side: one zoom-14 tile at zoom-16 resolution, plus margins
REGION = (32.50, -120.35, 34.15, -117.05)   # south, west, north, east: the map's bounds (to 34.1 N), U.S. side
DEPTH_M = -122.0                      # build where any water is shallower than this (400 ft)
PLACES = json.load(open(os.path.join(HERE, "depth_places.json"))); TIDE = PLACES["tide"]
REV = 2                               # raise it by one each time --fix builds squares again: the app asks for them under a new address
PAUSE = 4.0                           # seconds between requests to NOAA with --fix, one at a time
FADE = 64                             # canvas pixels (about 128 m) over which the blend fades to NOAA at an unbuilt neighbor


# ---------- reading the USGS model in pieces (tiled GeoTIFF over HTTP range requests) ----------
_T = {1: ("B", 1), 2: ("c", 1), 3: ("H", 2), 4: ("I", 4), 5: ("I", 4), 11: ("f", 4), 12: ("d", 8), 16: ("Q", 8), 17: ("q", 8), 6: ("b", 1), 8: ("h", 2), 9: ("i", 4)}


def http(url, a=None, n=None, tries=5, timeout=120):
    err = None
    for k in range(tries):
        try:
            h = {"Range": f"bytes={a}-{a + n - 1}"} if a is not None else {}
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(2 * (k + 1))
    raise err


class RTiff:
    """One USGS tile: header read once, 512 x 512 blocks fetched in parallel and kept in a small LRU cache."""
    POOL = None

    def __init__(self, url, cache_blocks=160):
        self.url = url; h = http(url, 0, 65536); self.bo = bo = "<" if h[:2] == b"II" else ">"
        big = struct.unpack(bo + "H", h[2:4])[0] == 43
        off = struct.unpack(bo + ("Q" if big else "I"), h[8:16] if big else h[4:8])[0]
        at = lambda o, n: h[o:o + n] if o + n <= len(h) else http(url, o, n)
        n = struct.unpack(bo + ("Q" if big else "H"), at(off, 8 if big else 2))[0]; ent = 20 if big else 12
        raw = at(off + (8 if big else 2), n * ent); t = {}
        for i in range(n):
            e = raw[i * ent:(i + 1) * ent]
            if big: tag, typ, cnt = struct.unpack(bo + "HHQ", e[:12]); val = e[12:20]
            else: tag, typ, cnt = struct.unpack(bo + "HHI", e[:8]); val = e[8:12]
            fmt, sz = _T.get(typ, ("B", 1)); k = cnt * 2 if typ == 5 else cnt; size = k * sz
            data = val[:size] if size <= len(val) else at(struct.unpack(bo + ("Q" if big else "I"), val)[0], size)
            t[tag] = data if typ == 2 else struct.unpack(bo + fmt * k, data)
        self.W, self.H = t[256][0], t[257][0]; self.comp = t.get(259, (1,))[0]; self.pred = t.get(317, (1,))[0]
        assert t[258][0] == 32 and t.get(339, (1,))[0] == 3, "expected 32-bit float samples"
        self.TW, self.TH = t[322][0], t[323][0]; self.off, self.cnt = t[324], t[325]; self.tx = -(-self.W // self.TW)
        self.sx, self.sy = t[33550][0], t[33550][1]; tie = t[33922]; self.x0, self.y0 = tie[3] - tie[0] * self.sx, tie[4] + tie[1] * self.sy
        gk = t.get(34735, ()); keys = {gk[4 + 4 * i]: gk[4 + 4 * i + 3] for i in range(gk[3])} if gk else {}
        self.point = keys.get(1025) == 2                       # RasterPixelIsPoint: the tie point is a pixel's center
        pcs = keys.get(3072, 26911); assert pcs in (26910, 26911, 6339, 6340), f"unexpected projection {pcs}"
        self.zone = 10 if pcs in (26910, 6339) else 11
        nd = t.get(42113); self.nodata = float(nd.decode().strip("\0")) if nd else None
        self.cache = OrderedDict(); self.cap = cache_blocks; self.lock = threading.Lock()

    def _decode(self, d):
        d = zlib.decompress(d) if self.comp in (8, 32946) else d; n = self.TW * self.TH
        if self.pred == 3:   # floating-point predictor: bytes differenced along each row, stored most significant first
            b = np.frombuffer(d[:n * 4], np.uint8).reshape(self.TH, self.TW * 4)
            b = np.cumsum(b, axis=1, dtype=np.uint8).reshape(self.TH, 4, self.TW).transpose(0, 2, 1)
            a = np.ascontiguousarray(b).view(">f4").reshape(self.TH, self.TW).astype(np.float32)
        else:
            a = np.frombuffer(d[:n * 4], self.bo + "f4").reshape(self.TH, self.TW).astype(np.float32)
            if self.pred == 2: a = np.cumsum(a, axis=1)
        bad = ~np.isfinite(a) | (np.abs(a) > 1e5)
        if self.nodata is not None: bad |= np.abs(a - self.nodata) < 1e-3
        a[bad] = np.nan; return a

    def _fetch(self, k):
        c = self.cnt[k]
        return np.full((self.TH, self.TW), np.nan, np.float32) if c == 0 else self._decode(http(self.url, self.off[k], c))

    def blocks(self, keys):
        with self.lock: need = [k for k in keys if k not in self.cache]
        if need:
            got = dict(zip(need, RTiff.POOL.map(self._fetch, need)))
            with self.lock:
                for k, v in got.items(): self.cache[k] = v
        out = {}
        with self.lock:
            for k in keys: self.cache.move_to_end(k); out[k] = self.cache[k]
            while len(self.cache) > max(self.cap, len(keys) + 8): self.cache.popitem(last=False)
        return out

    def region(self, r0, r1, c0, c1):   # rows r0..r1-1, cols c0..c1-1 (clipped to the tile), NaN where no data
        out = np.full((r1 - r0, c1 - c0), np.nan, np.float32)
        ty0, ty1 = max(0, r0) // self.TH, (min(r1, self.H) - 1) // self.TH; tx0, tx1 = max(0, c0) // self.TW, (min(c1, self.W) - 1) // self.TW
        if ty1 < ty0 or tx1 < tx0: return out
        keys = [ty * self.tx + tx for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]; B = self.blocks(keys)
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                t = B[ty * self.tx + tx]; y0, x0 = ty * self.TH, tx * self.TW
                a0, a1 = max(r0, y0), min(r1, y0 + self.TH, self.H); b0, b1 = max(c0, x0), min(c1, x0 + self.TW, self.W)
                if a1 > a0 and b1 > b0: out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = t[a0 - y0:a1 - y0, b0 - x0:b1 - x0]
        return out


# ---------- UTM (GRS 80), forward only ----------
_A, _F = 6378137.0, 1 / 298.257222101; _E2 = _F * (2 - _F); _EP2 = _E2 / (1 - _E2); _K0 = 0.9996


def utm(lat, lon, zone):
    lat = np.radians(lat); lon = np.radians(lon); l0 = math.radians(-183 + 6 * zone); s = np.sin(lat); c = np.cos(lat)
    N = _A / np.sqrt(1 - _E2 * s * s); T = (s / c) ** 2; C = _EP2 * c * c; A = c * (lon - l0); e2 = _E2
    M = _A * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * lat - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * np.sin(2 * lat)
              + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * np.sin(4 * lat) - (35 * e2 ** 3 / 3072) * np.sin(6 * lat))
    x = _K0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * _EP2) * A ** 5 / 120) + 500000
    y = _K0 * (M + N * (s / c) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * _EP2) * A ** 6 / 720))
    return x, y


# ---------- tiles and coordinates ----------
def merc2ll(mx, my): return np.degrees(2 * np.arctan(np.exp(my / R_EARTH)) - math.pi / 2), np.degrees(mx / R_EARTH)
def tile_ll(z, x, y):   # south, west, north, east
    n = 2 ** z; w = x / n * 360 - 180; e = (x + 1) / n * 360 - 180
    nn = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))); s = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n)))); return s, w, nn, e
def ll2tile(lat, lon, z):
    n = 2 ** z; return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def noaa_grid(bbox, w, h, tries=5):   # NOAA's mosaic, elevation in meters, bilinear, in Web Mercator
    q = {"bbox": ",".join(f"{v:.3f}" for v in bbox), "bboxSR": 3857, "imageSR": 3857, "size": f"{w},{h}", "format": "tiff", "pixelType": "F32",
         "interpolation": "RSP_BilinearInterpolation", "noData": -99999, "f": "image"}
    err = None
    for k in range(tries):
        try:
            a = np.array(Image.open(io.BytesIO(http(NOAA + "?" + urllib.parse.urlencode(q), tries=2, timeout=180)))).astype(np.float32)
            if a.shape == (h, w): a[a < -20000] = np.nan; return a
            err = ValueError(f"size {a.shape}")
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(3 * (k + 1))
    raise err


def boundary():   # the U.S.-Mexico line the app uses (NOAA treaty boundary), lat/lon points from east to west
    return json.load(open(os.path.join(ROOT, "web", "data", "spots.json")))["boundary"]


def in_mexico(lat, lon, b):
    if lon >= b[0][1]: return lat < b[0][0]
    for k in range(len(b) - 1):
        (la1, lo1), (la2, lo2) = b[k], b[k + 1]
        if lo2 <= lon <= lo1: return lat < la1 + (lon - lo1) / (lo2 - lo1) * (la2 - la1)
    return lat < b[-1][0]


def candidates():
    """Zoom-14 tiles to build: U.S. side, inside the USGS model's tiles and the map's bounds, with water shallower than 400 ft
    somewhere in them (from a coarse NOAA grid, about 200 m)."""
    s, w, n, e = REGION; nx, ny = 1650, 830
    q = {"bbox": f"{w},{s},{e},{n}", "bboxSR": 4326, "imageSR": 4326, "size": f"{nx},{ny}", "format": "tiff", "pixelType": "F32", "noData": -99999, "f": "image"}
    g = np.array(Image.open(io.BytesIO(http(NOAA + "?" + urllib.parse.urlencode(q))))).astype(np.float32); g[g < -20000] = np.nan
    lat = n - (np.arange(ny) + .5) * (n - s) / ny; lon = w + (np.arange(nx) + .5) * (e - w) / nx
    b = boundary(); boxes = [bb for _, bb in TILES["tiles"]]; out = []
    x0, y0 = ll2tile(n, w, 14); x1, y1 = ll2tile(s, e, 14)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            ts, tw, tn, te = tile_ll(14, x, y)
            if not any(bw < te and be > tw and bs < tn and bn > ts for bw, bs, be, bn in boxes): continue
            if all(in_mexico(la, lo, b) for la in (ts, tn) for lo in (tw, te)): continue
            ii = np.where((lat >= ts - .002) & (lat <= tn + .002))[0]; jj = np.where((lon >= tw - .002) & (lon <= te + .002))[0]
            if not len(ii) or not len(jj): continue
            c = g[np.ix_(ii, jj)]
            if np.any((c < 0) & (c > DEPTH_M)): out.append((x, y))
    return out


# ---------- where NOAA's depths need help (depth_places.json; web/depth.js does the same to NOAA's tiles) ----------
def in_any(boxes, lat, lon):
    m = np.zeros(np.shape(lat), bool)
    for s, w, n, e in boxes: m |= (lat >= s) & (lat <= n) & (lon >= w) & (lon <= e)
    return m


def high_water(lat, lon): return in_any(TIDE["in"], lat, lon) & ~in_any(TIDE["notIn"], lat, lon)


def low_water(z, lat, lon):
    """NOAA's elevations (meters) measured from low water: where a model counts from high water, water is shallower by the tide,
    never by so much that it turns to land (a quarter meter at least). Land and missing data stay as they are."""
    up = TIDE["quarterMeters"] / 4
    with np.errstate(invalid="ignore"): return np.where(high_water(lat, lon) & (z < 0), np.minimum(-.25, z + up), z)


def wet(q, before):
    """Quarter-meters, after the correction and before it: what was water stays water (at least a quarter of a meter), also where the blend crosses zero."""
    return np.where((before < 0) & (q >= 0), -1, q)


def noaa_only(lat, lon):
    """The USGS model's share allowed at each spot: 0 in the places it is wrong, back to 1 over the same 128 m as at an unbuilt neighbor."""
    k = np.ones(np.shape(lat))
    for p in PLACES["noaaInstead"]["places"]:
        s, w, n, e = p["box"]; c = 111120 * np.cos(np.radians((s + n) / 2))
        dy = np.maximum(np.maximum(s - lat, lat - n), 0) * 111120; dx = np.maximum(np.maximum(w - lon, lon - e), 0) * c
        k = np.minimum(k, np.clip(np.hypot(dx, dy) / 128, 0, 1))
    return k


def near_fix(x, y):   # does either list touch this zoom-14 square, its one-sample edge or the fade around it?
    s, w, n, e = tile_ll(14, x, y); m = .0015   # about 160 m
    la, lo = np.meshgrid(np.linspace(s - m, n + m, 81), np.linspace(w - m, e + m, 81), indexing="ij")
    return bool(high_water(la, lo).any() or (noaa_only(la, lo) < 1).any())


# ---------- one zoom-14 tile ----------
def rough(z, px):   # fine detail (meters): what's left after a ~8 m blur, averaged over ~12 m
    hp = z - gaussian_filter(z, 4 / px); return np.sqrt(gaussian_filter(hp * hp, 6 / px))


_RT = OrderedDict()
def rt(name):   # the USGS tiles open in this process: the last 3 used (each keeps up to 160 MB of blocks; more ran out of memory)
    if name not in _RT: _RT[name] = RTiff(TILES["base"] + name)
    _RT.move_to_end(name)
    while len(_RT) > 3: _RT.popitem(last=False)
    return _RT[name]


def _coarse_utm(mx, my, zone, step=32):
    """UTM coordinates for every canvas pixel, worked out exactly on a coarse grid and filled in between (the mapping is so
    smooth over 2 km that the in-between error is far under a millimeter)."""
    n = mx.shape[0]; idx = np.unique(np.r_[np.arange(0, n, step), n - 1])
    lat, lon = merc2ll(mx[np.ix_(idx, idx)], my[np.ix_(idx, idx)]); X, Y = utm(lat, lon, zone)
    p = np.arange(n); k = np.clip(np.searchsorted(idx, p, side="right") - 1, 0, len(idx) - 2); t = (p - idx[k]) / (idx[k + 1] - idx[k])
    def up(A):
        a = A[k] * (1 - t)[:, None] + A[k + 1] * t[:, None]
        return a[:, k] * (1 - t)[None, :] + a[:, k + 1] * t[None, :]
    return up(X), up(Y)


def usgs_canvas(mx, my):
    """USGS elevations on the canvas: each pixel the mean of 2 x 2 bilinear samples inside it. NaN where the model has none."""
    lat_c, lon_c = merc2ll(mx[::64, ::64], my[::64, ::64]); bs, bw, bn, be = lat_c.min() - .002, lon_c.min() - .002, lat_c.max() + .002, lon_c.max() + .002
    files = [nm for nm, (fw, fs, fe, fn) in TILES["tiles"] if fw < be and fe > bw and fs < bn and fn > bs]
    offs = [(dx, dy) for dy in (-.25, .25) for dx in (-.25, .25)]; V = [np.full(mx.shape, np.nan) for _ in offs]
    for nm in files:
        r = rt(nm); XY = [_coarse_utm(mx + dx * P16, my - dy * P16, r.zone) for dx, dy in offs]
        CR = [((X - r.x0) / r.sx - (0 if r.point else .5), (r.y0 - Y) / r.sy - (0 if r.point else .5)) for X, Y in XY]
        ins = [(C > -.5) & (C < r.W - .5) & (R > -.5) & (R < r.H - .5) for C, R in CR]
        if not any(m.any() for m in ins): continue
        allC = np.concatenate([np.clip(C[m], 0, r.W - 1.001) for (C, R), m in zip(CR, ins) if m.any()])
        allR = np.concatenate([np.clip(R[m], 0, r.H - 1.001) for (C, R), m in zip(CR, ins) if m.any()])
        r0, c0 = int(allR.min()), int(allC.min()); r1, c1 = int(allR.max()) + 2, int(allC.max()) + 2
        Z = r.region(r0, r1, c0, c1)
        for (C, R), m, v in zip(CR, ins, V):
            m = m & np.isnan(v)
            if not m.any(): continue
            Cm = np.clip(C[m], 0, r.W - 1.001) - c0; Rm = np.clip(R[m], 0, r.H - 1.001) - r0
            i = Rm.astype(int); j = Cm.astype(int); fy = Rm - i; fx = Cm - j
            i1 = np.minimum(i + 1, Z.shape[0] - 1); j1 = np.minimum(j + 1, Z.shape[1] - 1)
            q = np.stack([Z[i, j], Z[i, j1], Z[i1, j], Z[i1, j1]]); wq = np.stack([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy])
            ok = np.isfinite(q); wq = np.where(ok, wq, 0); s_ = wq.sum(0)
            v[m] = np.where(s_ > .25, (np.nan_to_num(q) * wq).sum(0) / np.maximum(s_, 1e-9), np.nan)   # a corner with no data: use the rest
    S = np.stack(V); cnt = np.isfinite(S).sum(0)
    return np.where(cnt > 0, np.nansum(S, 0) / np.maximum(cnt, 1), np.nan).astype(np.float32)


def noaa_square(x, y, bb):   # NOAA's side of one square: from the blocks fetch_noaa() saved, or asked for alone
    f = os.path.join(WORK, "noaa", f"{x // BLOCK}_{y // BLOCK}.npy")
    if not os.path.exists(f): return noaa_grid(bb, CAN // 2, CAN // 2)
    i, j = (x % BLOCK) * 512, (y % BLOCK) * 512; return np.array(np.load(f, mmap_mode="r")[j:j + CAN // 2, i:i + CAN // 2])


BLOCK = 4   # squares on a side in one request with --fix: a sixteenth of the requests, the same pixels
def fetch_noaa(squares):
    """NOAA's mosaic under these squares, 16 to a request, one at a time with a pause. Kept in WORK, so a run that stops asks for nothing twice."""
    d = os.path.join(WORK, "noaa"); os.makedirs(d, exist_ok=True); want = sorted({(x // BLOCK, y // BLOCK) for x, y in squares}); n = 0
    side = BLOCK * 512 + MARG
    for bx, by in want:
        f = os.path.join(d, f"{bx}_{by}.npy")
        if os.path.exists(f): continue
        if n: time.sleep(PAUSE)
        gx, gy = bx * BLOCK * 1024 - MARG, by * BLOCK * 1024 - MARG; w = 2 * side * P16
        g = noaa_grid((-WORLD / 2 + gx * P16, WORLD / 2 - gy * P16 - w, -WORLD / 2 + gx * P16 + w, WORLD / 2 - gy * P16), side, side, tries=2); n += 1
        with open(f + ".tmp", "wb") as fh: np.save(fh, g)
        os.replace(f + ".tmp", f); print(f"NOAA block {bx},{by} ({n} requests this run, {len(want)} blocks in all)", flush=True)


def build(x14, y14, built):
    t0 = time.time()
    gx0, gy0 = x14 * 1024 - MARG, y14 * 1024 - MARG
    i = np.arange(CAN) + .5; mx_1 = -WORLD / 2 + (gx0 + i) * P16; my_1 = WORLD / 2 - (gy0 + i) * P16
    MX, MY = np.meshgrid(mx_1, my_1)
    lat_c = float(np.degrees(2 * math.atan(math.exp(my_1[CAN // 2] / R_EARTH)) - math.pi / 2)); px = P16 * math.cos(math.radians(lat_c))   # ground meters per pixel
    # NOAA's mosaic at zoom-15 resolution (its own data is 10-30 m), spread to the canvas by bilinear interpolation
    bb = (-WORLD / 2 + gx0 * P16, WORLD / 2 - (gy0 + CAN) * P16, -WORLD / 2 + (gx0 + CAN) * P16, WORLD / 2 - gy0 * P16)
    nq = noaa_square(x14, y14, bb)
    qx = -WORLD / 2 + (gx0 + 2 * np.arange(CAN // 2) + 1) * P16; qy = WORLD / 2 - (gy0 + 2 * np.arange(CAN // 2) + 1) * P16
    n0 = nq; nq = low_water(nq, *merc2ll(*np.meshgrid(qx, qy))).astype(np.float32)
    f = np.clip((np.arange(CAN) - .5) / 2, 0, CAN // 2 - 1.001); k = f.astype(int); t = f - k
    spread = lambda q: (q[k][:, k] * (1 - t)[None, :] + q[k][:, k + 1] * t[None, :]) * (1 - t)[:, None] + (q[k + 1][:, k] * (1 - t)[None, :] + q[k + 1][:, k + 1] * t[None, :]) * t[:, None]
    N = spread(nq); same = np.array_equal(nq, n0, equal_nan=True); N0 = N if same else spread(n0)
    U = usgs_canvas(MX, MY)
    okU, okN = np.isfinite(U), np.isfinite(N)
    # whichever model has more fine detail at each spot, handed off gradually
    Rn = rough(np.where(okN, N0, 0), px); Ru = rough(np.where(okU, U, np.where(okN, N0, 0)), px)   # by NOAA's own numbers: the correction moves no hand-off
    w = 1 / (1 + np.exp(-3 * np.log((Ru + 2e-4) / (Rn + 2e-4)))); w = np.where(okU, w, 0.0)
    w = gaussian_filter(w, 20 / px); w = np.where(okU, w, 0.0); fill = okU   # fill: where USGS may stand alone, NOAA having nothing
    if any(b[0] < np.degrees(2 * np.arctan(np.exp(my_1[0] / R_EARTH)) - math.pi / 2) + .002 and b[2] > np.degrees(2 * np.arctan(np.exp(my_1[-1] / R_EARTH)) - math.pi / 2) - .002
           and b[1] < np.degrees(mx_1[-1] / R_EARTH) + .002 and b[3] > np.degrees(mx_1[0] / R_EARTH) - .002 for b in (p["box"] for p in PLACES["noaaInstead"]["places"])): k_ = noaa_only(*merc2ll(MX, MY)); w = w * k_; fill = okU & (k_ > 0)   # (never inside a place where it is wrong: a hole stays a hole there)
    # fade to NOAA toward any neighbor that isn't built, so the edge meets NOAA's own tiles
    which = (np.floor((np.arange(CAN) - MARG) / 1024)).astype(int)   # -1, 0, 1: neighbor column/row each canvas pixel falls in
    unb = np.zeros((CAN, CAN), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if (dx or dy) and (x14 + dx, y14 + dy) not in built: unb |= (which[:, None] == dy) & (which[None, :] == dx)
    if unb.any(): w *= np.clip(distance_transform_edt(~unb) / FADE, 0, 1)
    blend = lambda M: np.where(okN, np.where(okU, w * U + (1 - w) * M, M), np.where(fill, U, np.nan))
    E = blend(N); E0 = E if same else blend(N0)   # E0: as if NOAA's were left alone, to keep its water water
    if not np.isfinite(E[MARG:-MARG, MARG:-MARG]).any(): return None
    res = {"x": x14, "y": y14, "kids": 0, "z14": False}

    def write(z, x, y, g, g0):
        q = np.where(np.isfinite(g), np.clip(np.round(g * 4), -32767, 8), -32768).astype(np.int32)   # land above 2 m stored as 2 m
        q = wet(q, np.round(g0 * 4))
        d = np.empty_like(q); d[:, 1:] = q[:, 1:] - q[:, :-1]; d[:, 0] = q[:, 0] - np.r_[0, q[:-1, 0]]
        raw = ((d + 32768) % 65536 - 32768).astype("<i2").tobytes()
        dd = os.path.join(OUT, str(z), str(x)); os.makedirs(dd, exist_ok=True)
        tmp = os.path.join(dd, f".{y}.bin.tmp"); open(tmp, "wb").write(b"SFD1" + zlib.compress(raw, 9)); os.replace(tmp, os.path.join(dd, f"{y}.bin"))

    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        water_any = False
        for cy in (0, 1):
            for cx in (0, 1):
                a0y, a0x = MARG + cy * 512 - 2, MARG + cx * 512 - 2
                g, g0 = (np.nanmean(e[a0y:a0y + 516, a0x:a0x + 516].reshape(258, 2, 258, 2), axis=(1, 3)) for e in (E, E0))
                if not np.isfinite(g).any(): continue   # nothing there at all (all land is still written: NOAA's tile next door may call some of it water)
                write(15, 2 * x14 + cx, 2 * y14 + cy, g, g0); res["kids"] |= 1 << (cy * 2 + cx)
        if res["kids"]:
            a0 = MARG - 4; write(14, x14, y14, *(np.nanmean(e[a0:a0 + 1032, a0:a0 + 1032].reshape(258, 4, 258, 4), axis=(1, 3)) for e in (E, E0))); res["z14"] = True
    inner = (slice(MARG, -MARG), slice(MARG, -MARG)); water = (E[inner] < -.5)
    res.update(water=round(float(water.mean()), 3), usgs=round(float((w[inner][water] > .5).mean()), 3) if water.any() else 0,
               diff_ft=round(float(np.nanmedian(np.abs((U - N)[inner][water & okU[inner] & okN[inner]])) * 3.28084), 2) if (water & okU[inner]).any() else None,
               sec=round(time.time() - t0, 1))
    return res


# ---------- driver ----------
def work(chunk):
    if RTiff.POOL is None: RTiff.POOL = cf.ThreadPoolExecutor(8)
    built = set(map(tuple, json.load(open(os.path.join(WORK, "candidates.json")))))
    out = []
    for x, y in chunk:
        try: r = build(x, y, built)
        except Exception as e:  # noqa: BLE001
            r = {"x": x, "y": y, "error": f"{type(e).__name__}: {e}"[:300]}
        if r is None: r = {"x": x, "y": y, "kids": 0, "z14": False, "empty": True}
        r["rev"] = REV
        with open(os.path.join(WORK, f"done.{os.getpid()}.jsonl"), "a") as fh: fh.write(json.dumps(r) + "\n")
        out.append(r)
    return out


def with_sonar():   # squares whose tiles hold ship sonar (ship_sonar.py): never built here, or the sonar would be lost
    ix = json.load(open(INDEX)) if os.path.exists(INDEX) else {}; return {tuple(c) for c in ix.get("sonar", {}).get("tiles", {}).get("14", [])}


def load_done(rev=None):   # rev: only the squares built with this REV (a work folder can hold an earlier run's)
    done = {}
    for fn in os.listdir(WORK):
        if fn.startswith("done.") and fn.endswith(".jsonl"):
            for line in open(os.path.join(WORK, fn)):
                try: r = json.loads(line)
                except ValueError: continue
                if "error" not in r and (rev is None or r.get("rev") == rev): done[(r["x"], r["y"])] = r
    return done


def write_index(done):
    old = json.load(open(INDEX)) if os.path.exists(INDEX) else {"tiles": []}; was = {tuple(r[:2]): r[4:] for r in old["tiles"]}   # a square keeps its fifth number, or phones would go back to its old address
    rows = sorted([r["x"], r["y"], r["kids"], 1 if r["z14"] else 0] + ([r["rev"]] if r.get("rev") else was.get((r["x"], r["y"]), [])) for r in done.values() if r.get("kids"))
    mine = with_sonar(); rows = sorted([r for r in rows if tuple(r[:2]) not in mine] + [r for r in old["tiles"] if tuple(r[:2]) in mine])   # squares joined with ship sonar stay as they are
    us = [r["usgs"] for r in done.values() if r.get("kids") and r.get("water")]
    out = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
           "src": "USGS CoNED Topobathymetric Model, Southern California and the Channel Islands (1 m), blended with NOAA NCEI's depth mosaic",
           "zooms": [14, 15], "tiles": rows,
           "stats": {"z14": sum(r[3] for r in rows), "z15": sum(bin(r[2]).count("1") for r in rows), "usgsShare": round(float(np.mean(us)), 3) if us else 0}}
    if "sonar" in old: out["sonar"] = old["sonar"]
    json.dump(out, open(INDEX, "w"), separators=(",", ":")); return out


def fix(workers, limit=0, only=()):
    """Build again only the squares depth_places.json touches (or just those of them asked for); the rest of the list and every other file stay as they are."""
    ix = json.load(open(INDEX)); have = [tuple(r[:2]) for r in ix["tiles"]]; json.dump(have, open(os.path.join(WORK, "candidates.json"), "w"))
    sonar = with_sonar(); todo = [c for c in have if c not in sonar and (not only or c in only) and near_fix(*c)]; print(f"{len(todo)} of {len(have)} squares to build again", flush=True); done = load_done(REV); left = [c for c in todo if c not in done]
    left.sort(key=by_usgs_tile); left = left[:limit] if limit else left; fetch_noaa(left); run(left, workers)
    done = load_done(REV); miss = [c for c in todo if c not in done]
    if miss: print(f"{len(miss)} left: run it again", flush=True); return
    want = set(todo)
    for r in ix["tiles"]:
        d = done.get(tuple(r[:2])) if tuple(r[:2]) in want else None
        if d: assert [d["kids"], int(d["z14"])] == r[2:4], ("a square changed shape", r, d); r[4:] = [REV]
    ix["fixed"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"); json.dump(ix, open(INDEX + ".tmp", "w"), separators=(",", ":")); os.replace(INDEX + ".tmp", INDEX); print("index marked", flush=True)


def by_usgs_tile(c):   # neighbors together, so the USGS blocks they share are read once: by USGS tile, then row, then column
    s, w, n, e = tile_ll(14, *c); la, lo = (s + n) / 2, (w + e) / 2
    return (next((k for k, (_, (bw, bs, be, bn)) in enumerate(TILES["tiles"]) if bw <= lo <= be and bs <= la <= bn), 999), c[1], c[0])


def run(todo, workers):
    print(f"{len(todo)} left", flush=True)
    chunks = [todo[i:i + 12] for i in range(0, len(todo), 12)]; t0 = time.time(); n = 0
    with mp.Pool(workers) as pool:
        for res in pool.imap_unordered(work, chunks):
            n += len(res); errs = [r for r in res if "error" in r]
            print(f"{n}/{len(todo)} in {time.time() - t0:.0f}s" + (f"; errors: {errs[:2]}" if errs else ""), flush=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=2); ap.add_argument("--only", default=""); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--index-only", action="store_true"); ap.add_argument("--fix", action="store_true"); a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True); cpath = os.path.join(WORK, "candidates.json")
    want = {tuple(map(int, s.split(","))) for s in a.only.split(";") if s}
    if a.fix: return fix(a.workers, a.limit, want)
    if not os.path.exists(cpath): json.dump(candidates(), open(cpath, "w"))
    cand = [tuple(c) for c in json.load(open(cpath))]; print(f"{len(cand)} zoom-14 tiles to build", flush=True)
    if a.index_only: print(write_index(load_done())["stats"]); return
    done = load_done(); sonar = with_sonar(); todo = [c for c in cand if c not in done and c not in sonar]
    if want: todo = [c for c in todo if c in want]
    todo.sort(key=by_usgs_tile)
    if a.limit: todo = todo[:a.limit]
    run(todo, a.workers)
    st = write_index(load_done()); print("index:", st["stats"], flush=True)


if __name__ == "__main__":
    main()
