"""Wind, gusts, seas, rain chance and fog for the map's Wind mode (web/data/wind.json).

Source: the National Weather Service's gridded forecast (NDFD), the forecast behind every NWS point and marine forecast, read from
the NWS digital.weather.gov service on a regular grid every 1/8 degree (about 7 nautical miles) over the whole map, including
northern Baja's waters (forecast there by NOAA's Ocean Prediction Center). The service answers at most 100 points per request, so
the grid goes in 16 requests. Phones get this one file with the rest of the data: the layer works offline once loaded, and no
phone tells the NWS where it's looking.

Frames: every 3 hours for 3 days, then every 6 hours to day 5. Values between the NWS's own times are interpolated
(direction along the shorter way round).

Packing: one JSON-safe character per point per frame (characters 35-126 without the backslash = values 0-90; "!" = no value),
rows from the south, west to east, so gzip squeezes the smooth fields hard. Units: s, g = knots; d = direction the wind comes FROM
in 4-degree steps; w = significant wave height in half feet; r = chance of rain in the 12 hours around the frame, in 2% steps;
x = 1-3 for patchy fog, areas of fog, widespread or dense fog, plus 4 when thunderstorms are possible.
"""
import bisect, datetime as dt, json, os, sys, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

OUT = "../web/data/wind.json"
API = "https://digital.weather.gov/xml/sample_products/browser_interface/ndfdXMLclient.php"
UA = "socal-fish-charts (github.com/kylenelson-Git/socal-fish-charts)"
LAT0, LON0, RES, NY, NX = 29.875, -120.5, 0.125, 36, 43   # the map's bounds (29.9-34.1 N, 120.3-115.4 W) plus a cell
CHUNK = 100
ELEMENTS = "wspd=wspd&wdir=wdir&wgust=wgust&waveh=waveh&pop12=pop12&wx=wx"
HOURS = [3 * i for i in range(25)] + [72 + 6 * i for i in range(1, 9)]
ALPHA = "".join(chr(c) for c in range(35, 127) if c != 92)
NIL = "{http://www.w3.org/2001/XMLSchema-instance}nil"
H = dt.timedelta(hours=1)


def fetch(pts):
    q = f"{API}?listLatLon={urllib.parse.quote(' '.join(f'{a:.3f},{b:.3f}' for a, b in pts))}&product=time-series&{ELEMENTS}"
    err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": UA}), timeout=120) as r:
                x = r.read()
            if b"<dwml" not in x[:2000]: raise ValueError(x[:200].decode("utf-8", "replace"))
            return x
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(5 * (attempt + 1))
    raise err


def series(times, el):
    """(sorted unix times, values) without the empty ones"""
    vals = [None if (v.text is None or v.get(NIL) == "true" or not v.text.strip()) else float(v.text) for v in el.findall("value")]
    pairs = sorted((t.timestamp(), v) for t, v in zip(times, vals) if v is not None)
    return [p[0] for p in pairs], [p[1] for p in pairs]


def fogcode(wc):
    code = 0
    for v in wc.findall("value"):
        kind, cov, inten = (v.get("weather-type") or ""), (v.get("coverage") or ""), (v.get("intensity") or "")
        if "fog" in kind: code = max(code & 3, 3 if cov == "widespread" or inten in ("heavy", "dense") else 2 if cov == "areas" else 1) | (code & 4)
        if "thunder" in kind: code |= 4
    return code


def parse(xml, pts):
    data = ET.fromstring(xml).find("data")
    if data is None: raise ValueError("no data in the NWS answer")
    lays = {}
    for tl in data.findall("time-layout"):
        st = [dt.datetime.fromisoformat(s.text) for s in tl.findall("start-valid-time")]
        en = [dt.datetime.fromisoformat(s.text) for s in tl.findall("end-valid-time")]
        lays[tl.findtext("layout-key")] = (st, en)
    keys = {}
    for loc in data.findall("location"):
        k, p = loc.findtext("location-key"), loc.find("point")
        keys[k] = (float(p.get("latitude")), float(p.get("longitude")))
    out = [None] * len(pts)
    for p in data.findall("parameters"):
        key = p.get("applicable-location", "")
        if not key.startswith("point"): continue
        i = int(key[5:]) - 1
        if not (0 <= i < len(pts)) or abs(keys[key][0] - pts[i][0]) > .02 or abs(keys[key][1] - pts[i][1]) > .02:
            raise ValueError(f"{key} came back at {keys.get(key)}, asked for {pts[i] if 0 <= i < len(pts) else '?'}")
        rec = {}
        lay = lambda el: lays.get(el.get("time-layout"), ([], []))
        for ws in p.findall("wind-speed"): rec["s" if ws.get("type") == "sustained" else "g"] = series(lay(ws)[0], ws)
        for d in p.findall("direction"):
            if d.get("type") == "wind": rec["d"] = series(lay(d)[0], d)
        for w in p.findall("water-state"):
            wv = w.find("waves")
            if wv is not None: rec["w"] = series(lay(w)[0], wv)
        for pp in p.findall("probability-of-precipitation"):
            st, en = lay(pp)
            vals = [None if (v.text is None or v.get(NIL) == "true") else float(v.text) for v in pp.findall("value")]
            rec["r"] = [(a.timestamp(), b.timestamp(), v) for a, b, v in zip(st, en, vals) if v is not None]
        for wx in p.findall("weather"):
            st = lay(wx)[0]
            rec["x"] = sorted((t.timestamp(), fogcode(wc)) for t, wc in zip(st, wx.findall("weather-conditions")))
        out[i] = rec
    return out


def at(ser, t, angle=False):
    ts, vs = ser
    if not ts: return None
    k = bisect.bisect_left(ts, t)
    if k < len(ts) and ts[k] == t: return vs[k]
    a, b = (k - 1 if k > 0 else None), (k if k < len(ts) else None)
    if a is not None and b is not None and ts[b] - ts[a] <= 6.5 * 3600:
        f = (t - ts[a]) / (ts[b] - ts[a]); v1, v2 = vs[a], vs[b]
        if angle: return (v1 + f * (((v2 - v1 + 540) % 360) - 180)) % 360
        return v1 + f * (v2 - v1)
    near = min((j for j in (a, b) if j is not None), key=lambda j: abs(ts[j] - t))
    return vs[near] if abs(ts[near] - t) <= 1.6 * 3600 else None


def rain_at(wins, t):
    for a, b, v in wins:
        if a <= t < b: return v
    return None


def x_at(seq, t):
    best = None
    for tt, c in seq:
        if tt <= t + 1800 and t - tt <= 3 * 3600: best = c
    return best


def ch(v, scale=1.0):
    return "!" if v is None else ALPHA[max(0, min(90, round(v * scale)))]


def live_copy():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, name = repo.split("/", 1)
    try:
        with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{name}/data/wind.json", timeout=60) as r: return r.read()
    except Exception:  # noqa: BLE001
        return None


def main():
    now = dt.datetime.now(dt.timezone.utc)
    pts = [(LAT0 + RES * j, LON0 + RES * i) for j in range(NY) for i in range(NX)]
    chunks = [pts[k:k + CHUNK] for k in range(0, len(pts), CHUNK)]
    try:
        with ThreadPoolExecutor(4) as ex: recs = [r for part in ex.map(lambda c: parse(fetch(c), c), chunks) for r in part]
        have = sum(1 for r in recs if r and r.get("s") and r["s"][0])
        if have < .7 * len(pts): raise ValueError(f"wind at only {have} of {len(pts)} points")
    except Exception as e:  # noqa: BLE001
        print(f"wind: NWS forecast unavailable ({e})")
        old = live_copy()
        if old:
            d = json.loads(old)
            if dt.datetime.fromisoformat(d["t"][-1]) > now + dt.timedelta(hours=24):
                open(OUT, "wb").write(old); print("wind: kept the last good copy from the live site"); return
        sys.exit(1)
    t0 = now.replace(minute=0, second=0, microsecond=0)
    frames = [t0 + h * H for h in HOURS]
    out = {k: [] for k in "sgdwrx"}
    for f in frames:
        t = f.timestamp()
        row = {k: [] for k in "sgdwrx"}
        for r in recs:
            r = r or {}
            row["s"].append(ch(at(r["s"], t) if "s" in r else None))
            row["g"].append(ch(at(r["g"], t) if "g" in r else None))
            d = at(r["d"], t, angle=True) if "d" in r else None
            row["d"].append("!" if d is None else ALPHA[round(d / 4) % 90])
            row["w"].append(ch(at(r["w"], t) if "w" in r else None, 2))
            row["r"].append(ch(rain_at(r["r"], t) if "r" in r else None, .5))
            row["x"].append(ch(x_at(r["x"], t) if "x" in r else None))
        for k in out: out[k].append("".join(row[k]))
    # drop frames past the end of the forecast (no wind anywhere)
    keep = [i for i in range(len(frames)) if sum(c != "!" for c in out["s"][i]) > .5 * len(pts)]
    frames = [frames[i] for i in keep]; out = {k: [v[i] for i in keep] for k, v in out.items()}
    res = {"built": now.isoformat(timespec="seconds"), "src": "National Weather Service gridded forecast (NDFD)",
           "lat0": LAT0, "lon0": LON0, "res": RES, "nx": NX, "ny": NY, "t": [f.isoformat(timespec="seconds") for f in frames], **out}
    json.dump(res, open(OUT, "w"), separators=(",", ":"))
    sea = sum(c != "!" for c in out["w"][0]); top = max(ALPHA.index(c) for s in out["s"] for c in s if c != "!")
    print(f"wind.json: {NX}x{NY} grid, {len(frames)} frames to {frames[-1]:%a %H:%M} UTC, waves at {sea} points, "
          f"strongest sustained wind {top} kn, {os.path.getsize(OUT) // 1024} KB")


if __name__ == "__main__":
    main()
