"""One-time: the Baja box's land as polygons, from NASA JPL MUR's own land mask (0.01 deg), for pipeline/baja_land.json.

The app cuts the water-temperature picture out of the land with these, as it does with the main chart's coastline. The mask
doesn't change, so this runs by hand (output committed), like places.py.

    python3 tools/make_baja_land.py            # writes pipeline/baja_land.json
"""
import io, json, os, sys, urllib.request
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.io import netcdf_file
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
from baja import BOX   # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline", "baja_land.json")
SERVERS = ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]


def rdp(pts, eps):
    if len(pts) < 3: return pts
    a, b = pts[0], pts[-1]; d = np.abs((b - a)[0] * (pts[:, 1] - a[1]) - (b - a)[1] * (pts[:, 0] - a[0])) / (np.hypot(*(b - a)) + 1e-12); i = int(np.argmax(d))
    if d[i] > eps: return np.vstack([rdp(pts[:i + 1], eps)[:-1], rdp(pts[i:], eps)])
    return np.array([a, b])


def simplify(s, eps):
    """rdp, also for closed rings (an eddy's isotherm, an island): split at the point farthest from the start first, or the
    two identical ends make every point look on the line and the ring collapses to nothing."""
    s = np.asarray(s, float)
    if len(s) > 3 and np.allclose(s[0], s[-1]):
        k = int(np.argmax(np.hypot(*(s - s[0]).T)))
        return np.vstack([rdp(s[:k + 1], eps)[:-1], rdp(s[k:], eps)])
    return rdp(s, eps)


def main():
    la0, la1, lo0, lo1 = BOX
    q = f"mask[(last)][({la0 - 0.02}):1:({la1 + 0.02})][({lo0 - 0.02}):1:({lo1 + 0.02})]".replace("[", "%5B").replace("]", "%5D")
    raw = None
    for s in SERVERS:
        try: raw = urllib.request.urlopen(urllib.request.Request(f"{s}/griddap/jplMURSST41.nc?{q}", headers={"User-Agent": "SoCalFishCharts"}), timeout=300).read(); break
        except Exception as e: print(s, e)  # noqa: BLE001
    with netcdf_file(io.BytesIO(raw), mmap=False) as f:
        lat = np.array(f.variables["latitude"][:], float); lon = np.array(f.variables["longitude"][:], float); m = np.array(f.variables["mask"][0], float)
    land = (m >= 2).astype(float)   # 1 water; 2 land; 5 lakes; 9 ice (MUR's flags): anything not open sea is land here
    print(f"mask {land.shape}, land {land.mean():.0%}")
    fig, ax = plt.subplots(); cs = ax.contourf(lon, lat, land, levels=[0.5, 1.5]); rings = []
    for seg in cs.allsegs[0]:
        for s in (seg if isinstance(seg, list) else [seg]):
            if len(s) < 4: continue
            r = simplify(s, 0.004)
            area = 0.5 * abs(np.dot(r[:, 0], np.roll(r[:, 1], 1)) - np.dot(r[:, 1], np.roll(r[:, 0], 1)))
            if len(r) >= 4 and area > 2e-5: rings.append([[round(float(x), 4), round(float(y), 4)] for x, y in r])
    plt.close(fig)
    json.dump({"src": "NASA JPL MUR SST land mask (0.01 deg), simplified to about 400 m", "rings": rings}, open(OUT, "w"), separators=(",", ":"))
    print(f"{len(rings)} rings, {sum(len(r) for r in rings)} points, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
