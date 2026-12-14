"""Up the coast, cell by cell (v0.36; Kyle, Dec 13, 11:57 AM): "uphill" and "downhill" follow the mainland coast directly inshore of
each point, not one fixed bearing. Moving up the coast (toward Point Conception) is uphill, down the coast (toward Mexico) downhill.

How: the mainland from the base layers this pipeline already builds (make_base.py: b_dmain.npy, the biggest connected piece of land,
California and Baja together, from NOAA NCEI's DEM Global Mosaic; no new download). Bays and harbors with mouths a few miles wide are
closed over (so inside San Diego Bay the coast is the open coast across its mouth). Each shore cell's direction
is the main axis of the shore within 6 nm of it (about 12 nm of coast, so headlands and harbor mouths don't swing it), pointed the way
the along-shore distance (b_U.npy, km from the chart's north edge) gets smaller: toward Point Conception. Every 0.05-degree cell of
the chart takes the direction of its nearest shore cell. West of Point Conception, and off the chart, there is none: the app then
gives the compass way only. Islands (v0.36 follow-up; Kyle, Dec 14, 7:41 AM: "Yes, follow the island's coast"): a cell within 5 nm of an
island's shore, and nearer it than the mainland's, follows that island's own shore (its main axis within 3 nm), pointed the same general
way as the mainland's up-coast there. A very small island (Santa Barbara Island, the Coronados) gives its long axis.

  python3 coastdir.py      (re)build b_coastdir.json from the base layers, and print a few places' bearings
The grid is static (the coast doesn't move), committed, and published inside currents.json as "coast" (currents.py); the app, the
current forecast's scores (forecast_currents.py), the model's scores (model_currents.py) and the Baja drift's (baja.py) all read it."""
import base64, json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "b_coastdir.json")
STEP = 0.05                       # degrees, the published grid
LAT0, LAT1, LON0, LON1 = 30.3, 34.5, -120.6, -115.8   # the chart's box (big_cfg.py)
CONCEPTION = (34.448, -120.471)   # the line's north end: west of it, no uphill or downhill
SMOOTH_NM = 6.0                   # radius of shore used for each direction (about 12 nm of coast)
CLOSE_KM = 3.0                    # bays and harbors with mouths under about twice this are closed over
NONE = 255
ISLE_NM = 5.0                     # a cell this close to an island's shore (and nearer it than the mainland's) follows the island's coast
ISLE_SMOOTH_NM = 3.0              # radius of island shore used for each direction (islands are small: Catalina is about 18 nm long)


def _build():
    from scipy.ndimage import binary_closing, binary_fill_holes
    from scipy.spatial import cKDTree
    b = json.load(open(os.path.join(HERE, "b_base.json"))); lon0, lat0, lon1, lat1 = b["bbox"]; nx, ny = b["nx"], b["ny"]
    dmain, sea, U = (np.load(os.path.join(HERE, f"{n}.npy")) for n in ("b_dmain", "b_sea", "b_U"))
    res = (lon1 - lon0) / (nx - 1); kx = 111.32 * math.cos(math.radians((lat0 + lat1) / 2)); ky = 110.95
    main = (dmain == 0) & ~sea                                        # the mainland (islands are land, but not this piece)
    r = int(round(CLOSE_KM / (res * ky))); yy, xx = np.mgrid[-r:r + 1, -r:r + 1]; disk = xx ** 2 + yy ** 2 <= r * r
    pad = r + 2; M = np.pad(main, pad, mode="edge")                   # the chart's edges carried on outward
    M = binary_fill_holes(binary_closing(M, structure=disk))[pad:-pad, pad:-pad]
    water = ~M; edge = np.zeros_like(M)
    edge[1:, :] |= water[:-1, :]; edge[:-1, :] |= water[1:, :]; edge[:, 1:] |= water[:, :-1]; edge[:, :-1] |= water[:, 1:]
    shore = M & edge                                                  # land cells (closed) next to water
    js, is_ = np.nonzero(shore); la, lo = lat0 + js * res, lon0 + is_ * res
    keep = lo >= CONCEPTION[1] - 1e-9                                 # the line runs from Point Conception south
    js, is_, la, lo = js[keep], is_[keep], la[keep], lo[keep]
    X = np.c_[(lo - lon0) * kx, (la - lat0) * ky]; T = cKDTree(X); Us = U[js, is_]
    rad = SMOOTH_NM * 1.852; up = np.full(len(X), np.nan)
    for k, nb in enumerate(T.query_ball_point(X, rad)):
        P = X[nb] - X[nb].mean(0)
        if len(nb) < 3: continue
        w, v = np.linalg.eigh(P.T @ P); t = v[:, 1]                     # the shore's main axis here
        p = (X[nb] - X[k]) @ t; c = np.cov(p, Us[nb])[0, 1] if np.ptp(p) > 0 else 0
        if c > 0: t = -t                                              # along-shore km grow down the coast: up is the other way
        up[k] = math.degrees(math.atan2(t[0], t[1])) % 360
    good = np.isfinite(up); X, up, la, lo = X[good], up[good], la[good], lo[good]; T = cKDTree(X)
    gy, gx = round((LAT1 - LAT0) / STEP) + 1, round((LON1 - LON0) / STEP) + 1
    GL, GO = np.meshgrid(LAT0 + np.arange(gy) * STEP, LON0 + np.arange(gx) * STEP, indexing="ij")
    _, nn = T.query(np.c_[(GO.ravel() - lon0) * kx, (GL.ravel() - lat0) * ky])
    mup = up[nn].copy()                                               # the mainland's up-coast bearing at every cell
    # Kyle, Dec 14, 7:41 AM: island shores get their own uphill and downhill, following the island's coast ("Yes, follow the island's coast";
    # 7:39 AM: "The coast around an island is pretty much the same as the actual california coast line"). An island here is land apart from
    # the mainland (islands inside a closed-over bay or harbor are the mainland's). A cell nearer an island's shore than the mainland's, and
    # within ISLE_NM of it, takes the main axis of that island's shore within ISLE_SMOOTH_NM, pointed the way that is within 90 degrees of
    # the mainland's up-coast bearing there (so up the island's coast is the same general way as up the mainland's).
    isl = (~sea) & ~((dmain == 0) & ~sea) & ~M
    iedge = np.zeros_like(isl); iedge[1:, :] |= sea[:-1, :]; iedge[:-1, :] |= sea[1:, :]; iedge[:, 1:] |= sea[:, :-1]; iedge[:, :-1] |= sea[:, 1:]
    ij, ii = np.nonzero(isl & iedge)
    if len(ij) >= 3:
        IX = np.c_[(lon0 + ii * res - lon0) * kx, (lat0 + ij * res - lat0) * ky]; IT = cKDTree(IX); iax = np.full(len(IX), np.nan)
        for k, nb in enumerate(IT.query_ball_point(IX, ISLE_SMOOTH_NM * 1.852)):
            if len(nb) < 3: continue
            P = IX[nb] - IX[nb].mean(0); w, v = np.linalg.eigh(P.T @ P); t = v[:, 1]
            iax[k] = math.degrees(math.atan2(t[0], t[1])) % 180          # the axis, either way along it
        ok = np.isfinite(iax); IX, iax = IX[ok], iax[ok]; IT = cKDTree(IX)
        G = np.c_[(GO.ravel() - lon0) * kx, (GL.ravel() - lat0) * ky]
        di, ni = IT.query(G); dm, _ = T.query(G)
        use = (di <= ISLE_NM * 1.852) & (di < dm)
        a = iax[ni[use]]; m = mup[use]
        a = np.where(np.abs((a - m + 540) % 360 - 180) <= 90, a, (a + 180) % 360)
        mup[use] = a
    out = np.round(mup / 2).astype(int) % 180
    out[GO.ravel() < CONCEPTION[1] - 1e-9] = NONE                    # west of Point Conception: none
    return {"v": 1, "about": "Up-coast bearing (degrees true / 2, one byte a cell, 255 = none), the mainland directly inshore, smoothed over about 12 nm; near an island's shore, that island's own coast (pipeline/coastdir.py)",
            "step": STEP, "lat0": LAT0, "lon0": LON0, "lat1": LAT1, "lon1": LON1, "ny": gy, "nx": gx,
            "b": base64.b64encode(out.astype(np.uint8).tobytes()).decode()}


_G = None


def grid():
    """The published grid: {step, lat0, lon0, lat1, lon1, ny, nx, b}; b: base64 bytes, row by row from the south-west corner."""
    global _G
    if _G is None:
        if os.path.exists(OUT): _G = json.load(open(OUT))
        else: _G = _build(); json.dump(_G, open(OUT, "w"), separators=(",", ":"))
        _G["_a"] = np.frombuffer(base64.b64decode(_G["b"]), dtype=np.uint8)
    return _G


def bearing(lat, lon, g=None):
    """Up-coast bearing, degrees true, at a point (the nearest cell), or None beyond the ends of the line or off the grid."""
    g = g or grid(); a = g.get("_a")
    if a is None: a = np.frombuffer(base64.b64decode(g["b"]), dtype=np.uint8)
    j, i = round((lat - g["lat0"]) / g["step"]), round((lon - g["lon0"]) / g["step"])
    if not (0 <= j < g["ny"] and 0 <= i < g["nx"]): return None
    v = int(a[j * g["nx"] + i]); return None if v == NONE else v * 2.0


def bearings(lat, lon):
    """Vectorized bearing(): arrays (any shape, broadcast) -> radians, NaN where there is none."""
    g = grid(); a = g["_a"].astype(float); a[a == NONE] = np.nan
    lat, lon = np.broadcast_arrays(np.asarray(lat, float), np.asarray(lon, float))
    j, i = np.round((lat - g["lat0"]) / g["step"]).astype(int), np.round((lon - g["lon0"]) / g["step"]).astype(int)
    ok = (j >= 0) & (j < g["ny"]) & (i >= 0) & (i < g["nx"])
    out = np.full(lat.shape, np.nan); out[ok] = a[j[ok] * g["nx"] + i[ok]] * 2.0
    return np.radians(out)


def along(u, v, lat, lon):
    """The part of (u east, v north) up the coast at each point: + uphill, - downhill, NaN where there's no up-coast."""
    b = bearings(lat, lon); return np.asarray(u) * np.sin(b) + np.asarray(v) * np.cos(b)


def published():
    """For currents.json: the grid without the decoded copy."""
    return {k: v for k, v in grid().items() if not k.startswith("_")}


if __name__ == "__main__":
    if os.path.exists(OUT): os.remove(OUT)
    _G = None; g = grid()
    print(f"b_coastdir.json: {g['ny']}x{g['nx']} cells of {STEP} deg, {len(g['b'])} characters")
    for n, la, lo in (("off Dana Point", 33.40, -117.75), ("off Long Beach", 33.70, -118.15), ("off Palos Verdes", 33.68, -118.40), ("Santa Barbara Channel", 34.35, -119.70),
                      ("off Point Loma", 32.68, -117.30), ("off Ensenada", 31.80, -116.75), ("back of Catalina", 33.38, -118.50), ("San Diego Bay", 32.70, -117.19),
                      ("Cortes Bank", 32.45, -119.12), ("west of Point Conception", 34.47, -120.55), ("off Point Dume", 33.98, -118.82), ("off Malibu", 34.0, -118.7),
                      ("off Ventura", 34.25, -119.35), ("off Oceanside", 33.18, -117.42), ("off La Jolla", 32.85, -117.30), ("off San Quintin", 30.45, -116.05)):
        print(f"  {n:28s} {bearing(la, lo)}")
