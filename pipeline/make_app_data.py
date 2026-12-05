"""Turns the pipeline's outputs into the app's data file: ../web/data/app.json.
Run after big_model.py, big_chl.py (optional), big_export.py and b_text.py."""
import base64, json, os, datetime as dt
import numpy as np

D = {r["k"]: r["v"] for r in json.loads(open("site/data.json").read())}
def q8(s):   # "i16:" meters -> "q8:" one byte per cell, code = round(sqrt(m) * 4.5), 0 = land
    m = np.frombuffer(base64.b64decode(s[4:]), dtype="<i2").astype(float); q = np.clip(np.rint(np.sqrt(np.clip(m, 0, None)) * 4.5), 0, 255)
    q[(m > 0) & (q < 1)] = 1; return "q8:" + base64.b64encode(q.astype("u1").tobytes()).decode()
H = json.load(open("b_headline.json"))
st = D["stats"]
has_chl = "ccube" in D and D.get("cdays", [None])[-1] == "comp"
out = {
    "v": 1,
    "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    "grid": {"lat0": D["bbox"][1], "lon0": D["bbox"][0], "res": D["res"], "nx": D["nx"], "ny": D["ny"]},
    "temp": D["fused"],            # best guess now, t8 (hundredths of °F, south row first)
    "depth": q8(D["depth"]),       # coarse depth in m, square-root steps (1-2 m near shore, ~15 m at 1000 m), used only when NOAA's detailed depth can't be read
    "range": D["range"], "days": D["days"], "sdays": D["sdays"],
    "brk": D["brk"], "iso": D.get("isoFused") or D.get("iso"), "contFm": D["contFm"],
    "land": D["land"], "rings": D["rings"],   # coastline; filled even-odd it covers land and leaves bays open
    "buoys": [{k: b[k] for k in ("id", "lat", "lon", "f", "t", "f24", "used", "name")} for b in D["buoys"]],
    "stats": {k: st[k] for k in ("buoyEnd", "fromSharp", "w", "loo", "looMax", "nbuoy")},
    "headline": {"h1": H["h1"], "lede": H["lede"], "buoyEnd": H["buoyEnd"]},
    "chl": None,
}
if has_chl:
    out["chl"] = {"now": D["ccube"][-1], "age": D["cage"], "days": D["cagedays"], "range": D["crange"]}
os.makedirs("../web/data", exist_ok=True)
json.dump(out, open("../web/data/app.json", "w"), separators=(",", ":"))
print("app.json", os.path.getsize("../web/data/app.json"), "bytes; chlorophyll", "yes" if has_chl else "no")
