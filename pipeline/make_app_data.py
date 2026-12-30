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
try: _l3s = json.load(open("fetch_report.json")).get("m_l3s") or {}
except (OSError, ValueError, AttributeError): _l3s = {}
SHARP_VIA = {"sharpVia": "NOAA/STAR ACSPO via NASA PO.DAAC"} if _l3s.get("via") else {}   # the map's credit when NASA's copy stands in (l3s_nasa.py)
has_chl = "ccube" in D and D.get("cdays", [None])[-1] == "comp"
out = {
    "v": 1,
    "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
    "grid": {"lat0": D["bbox"][1], "lon0": D["bbox"][0], "res": D["res"], "nx": D["nx"], "ny": D["ny"]},
    "temp": D["fused"],            # best guess now, t8 (hundredths of °F, south row first): 55 to 80.4 °F, kept for app versions from before Dec 7, 2026
    **({"temp15": D["fused15"]} if D.get("fused15") else {}),   # the same map on the 50 to 88.1 °F scale; the app reads this one when it's there (v0.18.4)
    "depth": q8(D["depth"]),       # coarse depth in m, square-root steps (1-2 m near shore, ~15 m at 1000 m), used only when NOAA's detailed depth can't be read
    "range": D["range"], "days": D["days"], "sdays": D["sdays"],
    "brk": D["brk"], "iso": D.get("isoFused") or D.get("iso"), "contFm": D["contFm"],
    "land": D["land"], "rings": D["rings"],   # coastline; filled even-odd it covers land and leaves bays open
    "buoys": [{k: b[k] for k in ("id", "lat", "lon", "f", "t", "f24", "used", "name")} for b in D["buoys"]],
    "stats": {**{k: st[k] for k in ("buoyEnd", "fromSharp", "w", "loo", "looMax", "nbuoy")},
              **{k: st[k] for k in ("src", "blendDay") if k in st}},   # only when the build had no sharp map: "blend" and the blend's day
    **SHARP_VIA,
    "headline": {"h1": H["h1"], "lede": H["lede"], "buoyEnd": H["buoyEnd"]},
    "chl": None,
}
if has_chl:
    out["chl"] = {"now": D["ccube"][-1], "age": D["cage"], "days": D["cagedays"], "range": D["crange"],
                  "pm": bool(D.get("cpm")),   # afternoon looks fill Sentinel-3's cloud gaps in this map
                  "pmBy": D.get("cpmBy"),     # whose: "NOAA-20/21", "NOAA-20/21 + Aqua", "Aqua" (v0.18.1)
                  # per entry of days: the satellites a day is mostly built from on their usual match ("Aqua"), else None; only when
                  # a day has one (big_chl.py, Dec 15, 2026). The app labels it "Dec 13 (Aqua, estimated calibration)"; days stays "Dec 13"
                  **({"est": D["cest"]} if any(D.get("cest") or []) else {}),
                  **({"pass": D["cpass"]} if D.get("cpass") else {}),   # the newest day is mostly one PACE pass: {t, pct}, for the label "Color 12 PM"
                  **({"s3": False} if D.get("cs3") is False else {}),   # NOAA-21 alone (big_chl.py): the app's credit and note leave Sentinel-3 out
                  "cbrk": (D.get("cbrk") or [[]])[-1]}   # the color-break lines on this map (1.33x a nm, big_chl.py), read by the Trip plan (Kyle, Dec 13: "use them"); already built, no new download
os.makedirs("../web/data", exist_ok=True)
# the last six days for the history slider (loaded by the page only when someone opens it): each day's sharp satellite map,
# filled with that day's blend where clouds hid the water, and that day's temperature breaks
def fill(sharp, blend):   # both on one scale, labelled before the ":" (t16 since Dec 15, 2026: 45 to 85.6 F; t8 before)
    tag, tb = sharp.split(":", 1)[0], blend.split(":", 1)[0]
    if tag != tb: raise ValueError(f"the sharp map ({tag}) and the blend ({tb}) are on different scales")
    a = np.frombuffer(base64.b64decode(sharp.split(":", 1)[1]), "u1"); b = np.frombuffer(base64.b64decode(blend.split(":", 1)[1]), "u1")
    sea = b != 255; clear = (a != 255) & sea
    return tag + ":" + base64.b64encode(np.where(a == 255, b, a).astype("u1").tobytes()).decode(), round(100 * float(clear.sum()) / max(1, int(sea.sum())))
def history_days(D):   # each day: "t" the t8 map exactly as before (55 to 80.4 F, for apps from before Dec 15, 2026, whose unpack() has no t16,
    # e.g. an installed iPhone build reading the live site), and "t16" the same map on 45 to 85.6 F, which this app reads first
    # The export's sea mask is common to both scales, including days with no blend.
    sea = np.frombuffer(base64.b64decode(D["sea"].split(":", 1)[1]), "u1") if "sea" in D else None
    def water(s):
        if sea is None: return s
        tag, data = s.split(":", 1)
        cells = np.frombuffer(base64.b64decode(data), "u1").copy()
        cells[sea == 0] = 255
        return tag + ":" + base64.b64encode(cells).decode()
    days = []
    for k, day in enumerate(D["sdays"]):
        mk = next((i for i, d in enumerate(D["days"]) if d[:10] == day[:10]), None)
        sharp = water(D["scube"][k])
        t, clear = fill(sharp, water(D["cube"][mk])) if mk is not None else (sharp, None)
        e = {"day": day[:10], "t": t, "clear": clear, "brk": D["brkSharp"][k]}
        if D.get("scube16"):
            sharp16 = water(D["scube16"][k])
            e["t16"] = fill(sharp16, water(D["cube16"][mk]))[0] if mk is not None else sharp16
        # Evidence is optional. Never infer it from a filled temperature or clear percentage.
        masks = D.get("seen")
        if (sea is not None and isinstance(masks, list) and len(masks) == len(D["sdays"])
                and isinstance(masks[k], str) and len(masks[k]) == 4 * ((sea.size + 23) // 24)):
            try:
                bits = np.frombuffer(base64.b64decode(masks[k], validate=True), "u1")
            except ValueError:
                bits = None
            if (bits is not None and bits.size == (sea.size + 7) // 8 and bits.size
                    and not int(bits[-1]) & ((1 << (-sea.size % 8)) - 1)
                    and base64.b64encode(bits).decode() == masks[k]):
                source = sharp16 if "t16" in e else sharp
                sharp_cells = np.frombuffer(base64.b64decode(source.split(":")[1]), "u1")
                seen = np.unpackbits(bits)[:sea.size] & (sharp_cells != 255) & (sea != 0)
                e["seen"] = base64.b64encode(np.packbits(seen)).decode()
        days.append(e)
    return days
hist = {"v": 1, "built": out["built"], "note": "Satellite where the water was clear that day, the daily blend under clouds", "days": history_days(D)}
json.dump(hist, open("../web/data/history.json", "w"), separators=(",", ":"))
print("history.json", os.path.getsize("../web/data/history.json"), "bytes;", ", ".join(f"{d['day']} {d['clear']}% clear" for d in hist["days"]))
json.dump(out, open("../web/data/app.json", "w"), separators=(",", ":"))
print("app.json", os.path.getsize("../web/data/app.json"), "bytes; chlorophyll", "yes" if has_chl else "no")
