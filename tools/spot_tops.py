"""Re-set built-in spots from NOAA's depth survey alone (run on GitHub: .github/workflows/spot-tops.yml).

For each spot below, reads NOAA NCEI's bathymetry/topography mosaic around the spot's current mark and prints where the
mark should go: "top" = the shallowest point within the radius (a bank or high spot), "island" = the middle of the land
in the box (islands). Nothing is written; the printed JSON lines are copied into web/data/spots.json by hand, so the
marks come from NOAA's survey rather than any fishing list.

    python3 tools/spot_tops.py                 every spot below
    python3 tools/spot_tops.py f125=2.5        just these spots, with a wider search radius (nautical miles)
    python3 tools/spot_tops.py f125=3:125      the local high spot within 3 nm whose top is closest to 125 fathoms
                                               (for a knoll on a slope, where the shallowest point is just upslope)
"""
import io, json, math, sys, time, urllib.parse, urllib.request
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
import polite; polite.install()   # NOAA requests: our user agent with the contact, and counted (pipeline/polite.py)
import numpy as np
from PIL import Image

DEM = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage"
UA = polite.UA   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com (polite.py)
# id: (mode, radius in nautical miles for "top" or half-size in degrees for "island")
JOBS = {
    "nine_n": ("top", 1.5), "nine_s": ("top", 1.5), "f43": ("top", 1.5), "f125": ("top", 1.5), "avalonb": ("top", 1.5),
    "tanner": ("top", 3.0), "cortes": ("top", 3.0),
    "coronados": ("island", 0.07), "todossantos": ("island", 0.05), "sanmartin": ("island", 0.04),
}
PX = 0.0008   # degrees per pixel, about 90 m north-south


def grid(s, w, n, e):
    nx, ny = max(8, round((e - w) / PX)), max(8, round((n - s) / PX))
    q = {"bbox": f"{w},{s},{e},{n}", "bboxSR": 4326, "imageSR": 4326, "size": f"{nx},{ny}", "format": "tiff",
         "pixelType": "F32", "interpolation": "RSP_BilinearInterpolation", "noData": -99999, "f": "image"}
    err = None
    for k in range(4):
        try:
            req = urllib.request.Request(DEM + "?" + urllib.parse.urlencode(q), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                a = np.array(Image.open(io.BytesIO(r.read()))).astype(np.float64)
            if a.shape != (ny, nx): raise ValueError(f"size {a.shape}")
            a[a < -20000] = np.nan
            lat = n - (np.arange(ny) + .5) * (n - s) / ny
            lon = w + (np.arange(nx) + .5) * (e - w) / nx
            return a, lat, lon
        except Exception as ex:  # noqa: BLE001
            err = ex; time.sleep(3 * (k + 1))
    raise err


def main():
    spots = {s["id"]: s for s in json.load(open("web/data/spots.json"))["spots"]}
    jobs = JOBS
    if len(sys.argv) > 1:
        jobs = {}
        for a in " ".join(sys.argv[1:]).split():
            sid, _, rad = a.partition("=")
            mode, r = JOBS.get(sid, ("top", 1.5))
            rad, _, target = rad.partition(":")
            if target: mode = f"knoll{float(target)}"
            jobs[sid] = (mode, float(rad) if rad else r)
    for sid, (mode, r) in jobs.items():
        s = spots.get(sid)
        if not s: print(json.dumps({"id": sid, "error": "not in spots.json"})); continue
        la0, lo0 = s["lat"], s["lon"]
        try:
            if mode == "top":
                dla = r / 60; dlo = r / 60 / math.cos(math.radians(la0))
                a, lat, lon = grid(la0 - dla, lo0 - dlo, la0 + dla, lo0 + dlo)
                LA, LO = np.meshgrid(lat, lon, indexing="ij")
                d_nm = np.hypot((LA - la0) * 60, (LO - lo0) * 60 * math.cos(math.radians(la0)))
                z = np.where((d_nm <= r) & (a < 0), a, np.nan)
                if np.all(np.isnan(z)): raise ValueError("no water in range")
                i, j = np.unravel_index(np.nanargmax(z), z.shape)
                out = {"id": sid, "n": s["n"], "lat": round(float(lat[i]), 5), "lon": round(float(lon[j]), 5),
                       "top_m": round(-float(a[i, j]), 1), "top_fm": round(-float(a[i, j]) / 1.8288), "moved_nm": round(float(d_nm[i, j]), 2),
                       "old_dep": s.get("dep")}
            elif mode.startswith("knoll"):
                want = float(mode[5:]) * 1.8288
                dla = r / 60; dlo = r / 60 / math.cos(math.radians(la0))
                a, lat, lon = grid(la0 - dla, lo0 - dlo, la0 + dla, lo0 + dlo)
                LA, LO = np.meshgrid(lat, lon, indexing="ij")
                d_nm = np.hypot((LA - la0) * 60, (LO - lo0) * 60 * math.cos(math.radians(la0)))
                k = 3   # a peak is the highest point within 3 pixels (about 270 m) every way
                pad = np.pad(np.nan_to_num(a, nan=-1e9), k, constant_values=-1e9)
                peak = np.ones(a.shape, bool)
                for di in range(-k, k + 1):
                    for dj in range(-k, k + 1):
                        if di or dj: peak &= a >= pad[k + di:k + di + a.shape[0], k + dj:k + dj + a.shape[1]]
                ok = peak & (d_nm <= r) & (a < 0)
                if not ok.any(): raise ValueError("no high spot in range")
                cand = [(abs(-a[i, j] - want) / 1.8288 + d_nm[i, j] * 2, i, j) for i, j in zip(*np.where(ok))]
                cand.sort()
                out = {"id": sid, "n": s["n"], "mode": f"knoll near {mode[5:]} fm"}
                for rank, (_, i, j) in enumerate(cand[:3]):
                    out[f"c{rank}"] = {"lat": round(float(lat[i]), 5), "lon": round(float(lon[j]), 5), "top_fm": round(-float(a[i, j]) / 1.8288),
                                       "moved_nm": round(float(d_nm[i, j]), 2)}
            else:
                a, lat, lon = grid(la0 - r, lo0 - r, la0 + r, lo0 + r)
                land = a > 0
                if not land.any(): raise ValueError("no land in the box")
                LA, LO = np.meshgrid(lat, lon, indexing="ij")
                cla, clo = float(LA[land].mean()), float(LO[land].mean())
                moved = math.hypot((cla - la0) * 60, (clo - lo0) * 60 * math.cos(math.radians(la0)))
                out = {"id": sid, "n": s["n"], "lat": round(cla, 5), "lon": round(clo, 5), "land_px": int(land.sum()),
                       "high_m": round(float(np.nanmax(a)), 1), "moved_nm": round(moved, 2)}
        except Exception as ex:  # noqa: BLE001
            out = {"id": sid, "error": str(ex)[:200]}
        print(json.dumps(out, ensure_ascii=False)); sys.stdout.flush()


if __name__ == "__main__":
    main()
