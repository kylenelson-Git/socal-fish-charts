"""Rock (hard bottom) tiles from the California Department of Fish and Wildlife's "Predicted Nearshore Benthic Substrates of
California" [ds3091] (CC BY 4.0): hard vs soft bottom at 10 m, from the California Seafloor Mapping Program's multibeam surveys
(seafloor roughness), with the shallow gap near the beach filled by interpolation. State waters (3 nm out from the mainland and
the islands) plus some federal waters.

Run once (the map doesn't change); no GIS libraries needed:
    curl -o /tmp/ds3091.zip https://filelib.wildlife.ca.gov/Public/BDB/GIS/BIOS/Public_Datasets/3000_3099/ds3091.zip
    unzip -j /tmp/ds3091.zip v1_final/tiff/ds3091.tif -d /tmp/ds3091
    python3 pipeline/rock.py /tmp/ds3091/ds3091.tif
Writes web/tiles/rock/{z}/{x}/{y}.png (zoom 9-14, only tiles with rock in them; orange, more see-through where rock is patchy)
and web/data/rock.json (the list of tiles, and a 0.01-degree grid of where the state's map has data, for the tap readout).

The GeoTIFF is a BigTIFF in California Albers (EPSG:3310), 74349 x 107325 pixels, 4-bit, LZW, 128-pixel tiles: Tiles reads just
the tiles needed; albers() is the EPSG:3310 projection (NAD83/GRS80, checked against the file's corners to within a meter).
"""
import json, math, os, struct, sys
import numpy as np

# ---------- EPSG:3310 California Albers ----------
A, F = 6378137.0, 1 / 298.257222101; E2 = 2 * F - F * F; E = math.sqrt(E2)
def _q(phi):
    s = np.sin(phi); return (1 - E2) * (s / (1 - E2 * s * s) - (1 / (2 * E)) * np.log((1 - E * s) / (1 + E * s)))
def _m(phi): s = np.sin(phi); return np.cos(phi) / np.sqrt(1 - E2 * s * s)
P1, P2, L0 = math.radians(34), math.radians(40.5), math.radians(-120)
NA = (_m(P1) ** 2 - _m(P2) ** 2) / (_q(P2) - _q(P1)); CA = _m(P1) ** 2 + NA * _q(P1); RHO0 = A * math.sqrt(CA - NA * _q(0.0)) / NA
def albers(lat, lon):
    lat = np.radians(lat); lon = np.radians(lon); rho = A * np.sqrt(CA - NA * _q(lat)) / NA; th = NA * (lon - L0)
    return rho * np.sin(th), RHO0 - rho * np.cos(th) - 4000000.0
X0, Y0, PX = -436523.9708845727, 459861.8048580466, 10.0   # the GeoTIFF's corner (ds3091.tfw) and pixel size

# ---------- BigTIFF tiles ----------
_T = {1: ("B", 1), 2: ("c", 1), 3: ("H", 2), 4: ("I", 4), 5: ("I", 4), 7: ("B", 1), 16: ("Q", 8), 17: ("q", 8), 18: ("Q", 8)}
def lzw(data):
    """TIFF LZW: MSB-first codes, 9 to 12 bits, 'early change'"""
    out = bytearray(); table = [bytes([i]) for i in range(256)] + [b"", b""]; width = 9; buf = nbits = pos = 0; prev = None; L = len(data)
    while True:
        while nbits < width and pos < L: buf = ((buf << 8) | data[pos]) & 0xFFFFFF; pos += 1; nbits += 8
        if nbits < width: break
        code = (buf >> (nbits - width)) & ((1 << width) - 1); nbits -= width
        if code == 256: table = table[:258]; width = 9; prev = None; continue
        if code == 257: break
        if prev is None: entry = table[code]
        elif code < len(table): entry = table[code]; table.append(prev + entry[:1])
        else: entry = prev + prev[:1]; table.append(entry)
        out += entry; prev = entry
        if len(table) + 1 >= (1 << width) and width < 12: width += 1
    return bytes(out)
class Tiles:
    def __init__(self, path):
        f = self.f = open(path, "rb"); h = f.read(16); bo = "<" if h[:2] == b"II" else ">"
        if struct.unpack(bo + "H", h[2:4])[0] != 43: raise ValueError("not a BigTIFF")
        f.seek(struct.unpack(bo + "Q", h[8:16])[0]); n = struct.unpack(bo + "Q", f.read(8))[0]; t = {}
        for _ in range(n):
            tag, typ, cnt = struct.unpack(bo + "HHQ", f.read(12)); raw = f.read(8); fmt, sz = _T.get(typ, ("B", 1))
            if typ == 5: cnt *= 2
            if cnt * sz <= 8: data = raw[:cnt * sz]
            else: here = f.tell(); f.seek(struct.unpack(bo + "Q", raw)[0]); data = f.read(cnt * sz); f.seek(here)
            t[tag] = struct.unpack(bo + fmt * cnt, data) if typ != 2 else data
        self.W, self.H, self.TW, self.TH = t[256][0], t[257][0], t[322][0], t[323][0]; self.off, self.cnt = t[324], t[325]
        if not (t[259][0] == 5 and t[258][0] == 4 and t.get(317, (1,))[0] == 1): raise ValueError("expected 4-bit LZW tiles without a predictor")
        self.tx = -(-self.W // self.TW); self._cache = {}
    def tile(self, ty, tx):
        k = ty * self.tx + tx
        if k in self._cache: return self._cache[k]
        o, c = self.off[k], self.cnt[k]
        if c == 0: v = np.zeros((self.TH, self.TW), np.uint8)
        else:
            self.f.seek(o); a = np.frombuffer(lzw(self.f.read(c)), np.uint8); need = self.TW * self.TH // 2
            a = a[:need] if len(a) >= need else np.pad(a, (0, need - len(a)))
            v = np.empty(self.TW * self.TH, np.uint8); v[0::2] = a >> 4; v[1::2] = a & 15; v = v.reshape(self.TH, self.TW)
        if len(self._cache) > 4096: self._cache.clear()
        self._cache[k] = v; return v
    def region(self, r0, r1, c0, c1):
        """rows r0..r1-1, cols c0..c1-1: 0 = no data or land, 1 = hard, 2 = soft"""
        out = np.zeros((r1 - r0, c1 - c0), np.uint8)
        for ty in range(max(0, r0) // self.TH, (min(r1, self.H) - 1) // self.TH + 1):
            for tx in range(max(0, c0) // self.TW, (min(c1, self.W) - 1) // self.TW + 1):
                t = self.tile(ty, tx); y0, x0 = ty * self.TH, tx * self.TW
                a0, a1 = max(r0, y0), min(r1, y0 + self.TH); b0, b1 = max(c0, x0), min(c1, x0 + self.TW)
                out[a0 - r0:a1 - r0, b0 - c0:b1 - c0] = t[a0 - y0:a1 - y0, b0 - x0:b1 - x0]
        return out

# ---------- the app's tiles ----------
BOUNDS = (32.52, -120.75, 34.60, -117.05)   # the chart's California waters (south, west, north, east): Point Arguello, Point Conception and
                                           # San Miguel (v0.18.1; it was 34.11 N, 120.32 W: Malibu and Santa Rosa Island) to the border
ZOOMS = range(9, 15)                       # zoom 14 is about 8 m a pixel here, the map's own 10 m; the app enlarges it past 14
SUB = {14: 2, 13: 3, 12: 4, 11: 6, 10: 8, 9: 8}   # samples per pixel side: the share of rock in each pixel sets its opacity
RGB = (255, 106, 0)                        # the app's rock orange
ALPHA = [0, 60, 80, 100, 120, 138, 154, 168, 180]   # 0-8 eighths rock
COV_RES = 0.005                            # the readout's "is this in the state's map" grid (about 500 m)
# Enclosed harbors and bays (south, west, north, east, closing radius in meters). Two uses:
# 1. The state's surveys mostly stopped outside them; where its map does reach in (entrance channels, narrow basins) it is an
#    interpolation from the shoreline's type, so bulkheads come out as thin rims of "hard". Those are dropped: inside each box,
#    water the open sea can't reach without squeezing through a gap narrower than twice the radius reads as soft. The seaward
#    side of the jetties and any reef outside stay; Los Angeles-Long Beach keeps its outer harbor (the gates are wide).
# 2. The boxes go into rock.json, and the app leaves its own rough-texture shading out of them: in a harbor the depth survey's
#    "rough bottom" is seawalls, docks and moored boats, and it used to outline every harbor in orange.
HARBORS = [("Marina del Rey", 33.950, -118.470, 33.992, -118.425, 200), ("King Harbor", 33.832, -118.402, 33.856, -118.383, 200),
           ("Los Angeles-Long Beach", 33.700, -118.300, 33.790, -118.130, 200), ("Alamitos and Anaheim bays", 33.705, -118.135, 33.775, -118.040, 200),
           ("Newport Harbor", 33.585, -117.945, 33.665, -117.860, 200), ("Dana Point Harbor", 33.450, -117.715, 33.470, -117.683, 200),
           ("Oceanside Harbor", 33.193, -117.412, 33.222, -117.378, 200), ("Agua Hedionda", 33.132, -117.348, 33.152, -117.298, 200),
           ("Mission Bay", 32.752, -117.262, 32.802, -117.198, 200), ("San Diego Bay", 32.580, -117.250, 32.740, -117.080, 700),
           ("Ensenada", 31.835, -116.645, 31.872, -116.600, 200),
           # v0.18.1, up the coast (boxes checked against NOAA's charted docks and jetties)
           ("Santa Barbara Harbor", 34.396, -119.702, 34.414, -119.682, 200), ("Ventura Harbor", 34.234, -119.276, 34.264, -119.250, 200),
           ("Channel Islands Harbor", 34.150, -119.238, 34.188, -119.212, 200), ("Port Hueneme", 34.138, -119.220, 34.160, -119.196, 200),
           ("Mugu Lagoon", 34.086, -119.110, 34.114, -119.038, 200)]
# the app's no-texture boxes: the harbor waters only, pulled in from the open coast where a box above reaches past the jetties
APP_BOXES = [[33.955, -118.462, 33.990, -118.428], [33.838, -118.400, 33.852, -118.388], [33.710, -118.290, 33.790, -118.135], [33.715, -118.125, 33.770, -118.045],
             [33.593, -117.940, 33.660, -117.865], [33.455, -117.708, 33.466, -117.688], [33.200, -117.403, 33.218, -117.385], [33.136, -117.342, 33.150, -117.300],
             [32.757, -117.252, 32.800, -117.200], [32.590, -117.238, 32.738, -117.085], [31.840, -116.640, 31.870, -116.605],
             [34.398, -119.700, 34.412, -119.684], [34.236, -119.274, 34.262, -119.252], [34.152, -119.236, 34.186, -119.214],
             [34.140, -119.218, 34.158, -119.198], [34.088, -119.108, 34.112, -119.040]]


def merc(la, lo, z):
    n = 2 ** z; return (lo + 180) / 360 * n, (1 - np.log(np.tan(np.radians(la)) + 1 / np.cos(np.radians(la))) / np.pi) / 2 * n


def unmerc(x, y, z):
    n = 2 ** z; return np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * y / n)))), x / n * 360 - 180


def enclosed(R, r0, c0, s_, w_, n_, e_, rad):
    """Inside the box (plus a margin so the open sea is in the picture), turn hard pixels to soft where the water is cut off from the
    sea: erode the water by `rad`, keep what still touches the picture's edge (the sea), grow it back by rad + 70 m; water beyond
    that is enclosed. Returns how many pixels changed. R is edited in place."""
    from scipy.ndimage import distance_transform_edt, label
    pad = int((rad * 3 + 600) / PX)
    xs, ys = albers(np.array([s_, s_, n_, n_]), np.array([w_, e_, w_, e_]))
    a0, a1 = int((Y0 - ys.max()) / PX) - r0 - pad, int((Y0 - ys.min()) / PX) - r0 + pad; b0, b1 = int((xs.min() - X0) / PX) - c0 - pad, int((xs.max() - X0) / PX) - c0 + pad
    a0, b0, a1, b1 = max(0, a0), max(0, b0), min(R.shape[0], a1), min(R.shape[1], b1)
    sub = R[a0:a1, b0:b1]; water = sub > 0
    if not water.any(): return 0
    core = distance_transform_edt(water) > rad / PX                       # water farther than rad from land (or from the map's edge)
    lb, n = label(core)
    if not n: open_ = np.zeros_like(water)
    else:
        edge = np.unique(np.concatenate([lb[0], lb[-1], lb[:, 0], lb[:, -1]])); edge = edge[edge > 0]
        open_ = np.isin(lb, edge)
    reach = distance_transform_edt(~open_) <= (rad + 70) / PX if open_.any() else open_
    shut = water & ~reach
    # only inside the box itself (the margin is there for the sea, not to be edited)
    inbox = np.zeros_like(water); inbox[pad:sub.shape[0] - pad, pad:sub.shape[1] - pad] = True
    hit = shut & inbox & (sub == 1); sub[hit] = 2
    return int(hit.sum())


def main(tif):
    from PIL import Image
    import base64, shutil
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
    T = Tiles(tif)
    la0, lo0, la1, lo1 = BOUNDS
    xs, ys = albers(np.array([la0, la0, la1, la1]), np.array([lo0, lo1, lo0, lo1]))
    c0, c1 = int((xs.min() - X0) / PX) - 4, int((xs.max() - X0) / PX) + 4; r0, r1 = int((Y0 - ys.max()) / PX) - 4, int((Y0 - ys.min()) / PX) + 4
    R = T.region(r0, r1, c0, c1); print(f"state map, chart area: {R.shape[1]} x {R.shape[0]} pixels; rock {int((R == 1).sum()):,}, sand/mud {int((R == 2).sum()):,}")
    for name, s_, w_, n_, e_, rad in HARBORS: print(f"{name}: {enclosed(R, r0, c0, s_, w_, n_, e_, rad):,} rim pixels dropped")
    def look(la, lo):
        la, lo = np.broadcast_arrays(la, lo); x, y = albers(la, lo); c = ((x - X0) / PX).astype(np.int64) - c0; r = ((Y0 - y) / PX).astype(np.int64) - r0
        ok = (r >= 0) & (r < R.shape[0]) & (c >= 0) & (c < R.shape[1]); v = np.zeros(la.shape, np.uint8); v[ok] = R[r[ok], c[ok]]; return v
    out = os.path.join(root, "tiles", "rock"); shutil.rmtree(out, ignore_errors=True)
    pal = [0] * (3 * 256)
    for k in range(9): pal[3 * k:3 * k + 3] = RGB
    have, total = {}, 0
    for z in ZOOMS:
        x0, y1 = merc(la0, lo0, z); x1, y0 = merc(la1, lo1, z); s = SUB[z]; have[z] = []
        for tx in range(int(x0), int(x1) + 1):
            for ty in range(int(y0), int(y1) + 1):
                # quick look at the tile's corners in the state's map first: skip tiles with no rock at all
                cla, clo = unmerc(np.array([tx, tx + 1, tx, tx + 1]), np.array([ty, ty, ty + 1, ty + 1]), z)
                cx, cy = albers(cla, clo); a0, a1 = int((Y0 - cy.max()) / PX) - r0 - 2, int((Y0 - cy.min()) / PX) - r0 + 3
                b0, b1 = int((cx.min() - X0) / PX) - c0 - 2, int((cx.max() - X0) / PX) - c0 + 3
                win = R[max(0, a0):max(0, a1), max(0, b0):max(0, b1)]
                if not win.size or not (win == 1).any(): continue
                g = (np.arange(256 * s) + .5) / s / 256
                la, lo = unmerc(tx + g[None, :], ty + g[:, None], z)
                frac = (look(la, lo) == 1).reshape(256, s, 256, s).mean(axis=(1, 3))
                idx = np.rint(frac * 8).astype(np.uint8)
                if not idx.any(): continue
                im = Image.fromarray(idx, "P"); im.putpalette(pal)
                d = os.path.join(out, str(z), str(tx)); os.makedirs(d, exist_ok=True)
                im.save(os.path.join(d, f"{ty}.png"), optimize=True, transparency=bytes(ALPHA + [0] * (256 - len(ALPHA))))
                have[z].append([tx, ty]); total += 1
        print(f"zoom {z}: {len(have[z])} tiles")
    # where the state's map has data (rock or sand/mud), on a 0.005-degree grid, for the tap readout and to keep the app's own
    # texture shading out of those waters
    nx, ny = int(round((lo1 - lo0) / COV_RES)), int(round((la1 - la0) / COV_RES))
    f = np.arange(5) / 5 + .1; LA = la0 + (np.arange(ny)[:, None] + f[None, :]).ravel() * COV_RES; LO = lo0 + (np.arange(nx)[:, None] + f[None, :]).ravel() * COV_RES
    v = look(LA[:, None] * np.ones(len(LO))[None, :], np.ones(len(LA))[:, None] * LO[None, :])
    cov = (v > 0).reshape(ny, 5, nx, 5).any(axis=(1, 3))
    bits = np.packbits(cov.ravel())   # row by row from the south, west to east; first cell = highest bit
    size = sum(os.path.getsize(os.path.join(dp, fn)) for dp, _, fns in os.walk(out) for fn in fns)
    meta = {"v": 1, "src": "California Department of Fish and Wildlife, Predicted Nearshore Benthic Substrates of California [ds3091], CC BY 4.0",
            "note": "Hard bottom from seafloor roughness in the state's multibeam surveys; near the beach, interpolated. Not for navigation.",
            "harbors": APP_BOXES, "z": [min(ZOOMS), max(ZOOMS)], "t": {str(z): sorted(v) for z, v in have.items()},
            "cov": {"lat0": la0, "lon0": lo0, "res": COV_RES, "nx": nx, "ny": ny, "bits": base64.b64encode(bits.tobytes()).decode()},
            "test": "tools/rock_test.py: against 1,893 NOAA chart bottom samples in these waters (Dec 2026, Point Conception to the border), this map finds rock "
                    "at 40-57% of rock samples (the app's texture shading 12-22%) and calls rock at 11-18% of sand/mud samples (4-8%): balanced accuracy 65-69% vs 54-57%"}
    json.dump(meta, open(os.path.join(root, "data", "rock.json"), "w"), separators=(",", ":"))
    print(f"{total} tiles, {size // 1024} KB; covered cells {int(cov.sum())} of {cov.size}; rock.json {os.path.getsize(os.path.join(root, 'data', 'rock.json')) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
