"""Charted structure and marine protected areas for the app. These change rarely: re-run every few months.

  web/data/structure.json  wrecks, obstructions, artificial reefs (fish havens), rocks and bottom samples
                           from NOAA's nautical charts (ENC Direct to GIS)
  web/data/mpa.json        California marine protected areas from CDFW (ds582)
  web/data/blocks.json     CDFW commercial fishing blocks, the numbers used on logbooks and fish tickets (ds3204)
  web/data/pipes.json      pipes on NOAA's charts: sewer outfalls, intakes, oil and gas lines (v0.25.0, Dec 11, 2026)

Usage: python3 static_layers.py          (all four files)
       python3 static_layers.py pipes    (only pipes.json)
"""
import datetime as dt, json, math, os, sys, urllib.parse, urllib.request

BOX = (-120.8, 30.2, -115.7, 34.6)        # lon0, lat0, lon1, lat1: the chart since v0.18, Point Conception and San Miguel
                                          # (it was 119.8 W, 33.9 N; NOAA charts and CDFW stop at the border)
ENC = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
MPA = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds582_fpu/FeatureServer/0/query"
BLOCKS = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds3204_fpu/FeatureServer/0/query"
OUT = "../web/data"
UA = {"User-Agent": "SoCalFishCharts (github.com/kylenelson-Git/socal-fish-charts)"}
# (service/layer, kind); larger-scale "approach" charts first, so their positions win when the coastal charts repeat a feature
LAYERS = [("enc_approach/MapServer/39", "wreck"), ("enc_coastal/MapServer/33", "wreck"),
          ("enc_approach/MapServer/36", "obstruction"), ("enc_coastal/MapServer/30", "obstruction"),
          ("enc_approach/MapServer/161", "obstruction"), ("enc_coastal/MapServer/118", "obstruction"),
          ("enc_approach/MapServer/37", "rock"), ("enc_coastal/MapServer/31", "rock"),
          ("enc_approach/MapServer/75", "bottom"), ("enc_coastal/MapServer/56", "bottom")]


def get(url, params):
    q = urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(f"{url}?{q}", headers=UA), timeout=120) as r:
        d = json.load(r)
    if "error" in d: raise RuntimeError(d["error"])
    return d


def query(layer, box, depth=0):
    """All features in the box; splits the box in four whenever the server's 1000-feature limit is hit."""
    d = get(f"{ENC}/{layer}/query", {"where": "1=1", "geometry": ",".join(map(str, box)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                                     "spatialRel": "esriSpatialRelIntersects", "outSR": 4326, "outFields": "*", "returnGeometry": "true", "f": "json"})
    feats = d.get("features", [])
    if d.get("exceededTransferLimit") and depth < 6:
        x0, y0, x1, y1 = box; xm, ym = (x0 + x1) / 2, (y0 + y1) / 2; feats = []
        for b in ((x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)): feats += query(layer, b, depth + 1)
    return feats


def point(g):
    if "x" in g: return g["y"], g["x"]
    ring = g["rings"][0]; return sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring)


def text(v): return " ".join(str(v).split()) if v not in (None, "", " ") else ""


def structure():
    items, seen = [], []
    for layer, kind in LAYERS:
        feats = query(layer, BOX)
        for f in feats:
            a = {k.upper().split(".")[-1]: v for k, v in f["attributes"].items()}
            la, lo = point(f["geometry"])
            if not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]): continue
            t, info = kind, ""
            if kind == "wreck":
                cat = text(a.get("CATWRK")).lower()
                t = "wreck" if "non-dangerous" in cat or "showing" in cat or not cat else "wreck!"   # wreck! = dangerous wreck
                info = "dangerous wreck" if t == "wreck!" else "wreck (shows above water)" if "showing" in cat else "wreck"
            elif kind == "obstruction":
                cat = text(a.get("CATOBS")).lower()
                t = "reef" if "fish haven" in cat else "foul" if "foul" in cat else "obstruction"
                info = "fish haven (artificial reef)" if t == "reef" else cat or "obstruction"
            elif kind == "rock":
                info = {3: "rock, always under water", 4: "rock that covers and uncovers", 5: "rock awash"}.get(a.get("WATLEV"), "rock")
            elif kind == "bottom":
                nat = text(a.get("NATSUR")).lower()
                if not nat or nat == "none": continue
                info = nat.replace(",", ", ")
                t = "b-rock" if "rock" in nat or "boulder" in nat or "stone" in nat else "b-gravel" if "gravel" in nat or "pebble" in nat or "cobble" in nat \
                    else "b-sand" if nat.startswith("sand") or nat.startswith("shell") else "b-mud" if "mud" in nat or "clay" in nat or "silt" in nat else "b-sand"
            dep = a.get("VALSOU")
            dft = round(dep * 3.28084) if isinstance(dep, (int, float)) and 0 < dep < 3000 else None
            name = text(a.get("OBJNAM"))[:60]
            dup = next((s for s in seen if s[0][:1] == t[:1] and abs(s[1] - la) < 4e-4 and abs(s[2] - lo) < 4.6e-4), None)   # about 40 m
            if dup:
                if name and not dup[3]: dup[3] = name
                continue
            row = [t, round(la, 5), round(lo, 5), name, dft, info]
            seen.append(row); items.append(row)
        print(f"{layer}: {len(feats)} features")
    counts = {}
    for r in items: counts[r[0]] = counts.get(r[0], 0) + 1
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "source": "NOAA Office of Coast Survey electronic charts (ENC Direct to GIS)",
            "note": "Charted features. Not for navigation.", "counts": counts, "items": items}


# Special closures limit where boats may go (seabird and seal and sea lion protection), not what may be caught: each one's own
# rule, from CDFW's pages (checked Dec 2026; a petition to change both was before the Fish and Game Commission in Oct 2026)
SPECIAL = {"San Miguel Island Special Closure": "special closure: boats must stay at least 300 yards off this shore all year, with some exceptions; check the CDFW rules",
           "Anacapa Island Special Closure": "special closure: no boats out to about 120 ft of water Jan 1–Oct 31 (brown pelican nesting), and no nets or traps "
                                             "in water under 20 ft; check the CDFW rules"}
def mpas():
    d = get(MPA, {"where": "1=1", "geometry": ",".join(map(str, BOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                  "outFields": "NAME,FULLNAME,Type,SHORTNAME", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": 0.0002, "f": "json"})
    out = []
    for f in d["features"]:
        a = f["attributes"]; ty = a.get("Type") or ""
        rule = ("no fishing of any kind" if ty in ("SMR", "FMR") or "No-Take" in ty else SPECIAL.get(a.get("NAME"))
                or ("special closure: boats may be kept out, all year or by season; check the CDFW rules" if "Special Closure" in ty
                    else "limited take: check the CDFW rules for what's allowed"))
        out.append({"name": a.get("NAME"), "full": a.get("FULLNAME"), "type": ty, "noTake": rule.startswith("no fishing"), "rule": rule,
                    "rings": [[[round(p[1], 5), round(p[0], 5)] for p in ring] for ring in f["geometry"]["rings"]]})
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "source": "California Department of Fish and Wildlife, Marine Protected Areas [ds582]",
            "note": "Not legal boundaries. Regulations: wildlife.ca.gov/Conservation/Marine/MPAs", "areas": out}


def rdp(pts, eps):
    if len(pts) < 3: return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]; dx, dy = bx - ax, by - ay; n = math.hypot(dx, dy)
    if n < 1e-12:
        i = max(range(len(pts)), key=lambda k: math.hypot(pts[k][0] - ax, pts[k][1] - ay))
        return rdp(pts[:i + 1], eps)[:-1] + rdp(pts[i:], eps) if i else pts
    dist = [abs(dx * (y - ay) - dy * (x - ax)) / n for x, y in pts]; i = max(range(len(pts)), key=dist.__getitem__)
    return rdp(pts[:i + 1], eps)[:-1] + rdp(pts[i:], eps) if dist[i] > eps else [pts[0], pts[-1]]


def clip(ring, box):
    """Sutherland-Hodgman: clip a ring of [lon, lat] points to the box (lon0, lat0, lon1, lat1)."""
    x0, y0, x1, y1 = box
    def cut(pts, inside, cross):
        out = []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            if inside(cur):
                if not inside(prev): out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev): out.append(cross(prev, cur))
        return out
    at_x = lambda x: (lambda p, q: [x, p[1] + (q[1] - p[1]) * (x - p[0]) / (q[0] - p[0])])
    at_y = lambda y: (lambda p, q: [p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]), y])
    for inside, cross in ((lambda p: p[0] >= x0, at_x(x0)), (lambda p: p[0] <= x1, at_x(x1)), (lambda p: p[1] >= y0, at_y(y0)), (lambda p: p[1] <= y1, at_y(y1))):
        ring = cut(ring, inside, cross)
        if not ring: return []
    return ring + [ring[0]] if ring[0] != ring[-1] else ring


def blocks():
    """CDFW commercial fishing blocks (10' x 10' grid, plus Mexican and offshore blocks). Shores simplified to about 150 m."""
    d = get(BLOCKS, {"where": "1=1", "geometry": ",".join(map(str, BOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                     "outFields": "Block_ID,locationDescription", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "f": "json"})
    out = []
    for f in d["features"]:
        a = f["attributes"]; bid = a.get("Block_ID")
        if not bid: continue
        rings = []
        for ring in f["geometry"]["rings"]:
            ring = clip([[p[0], p[1]] for p in ring], BOX)                       # the big Mexican block runs far down Baja
            if len(ring) < 4: continue
            r = rdp(ring, 0.0015)
            if len(r) > 300: r = rdp(ring, 0.006)
            if len(r) >= 4: rings.append([[round(p[1], 4), round(p[0], 4)] for p in r])
        if rings: out.append({"id": int(bid), "where": (a.get("locationDescription") or "").title(), "rings": rings})
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "source": "California Department of Fish and Wildlife, Commercial Fishing Blocks [ds3204], in use since Jan 1, 2025",
            "blocks": out}


# ---------- pipes (v0.25.0, Kyle's request of Dec 11, 2026: "mark this and other sewage pipes as pipes on the maps") ----------
# Lines, so they get their own file and no existing file changes shape (the new build reads those). The approach-scale charts
# are the only ones with pipes as lines (the coastal and harbor charts have none); overlapping charts repeat a pipe, so each is
# kept once. S-57 CATPIP: 2 outfall, 3 intake, 4 sewer, 6 supply; PRODCT: 1 oil, 2 gas. Most of the Bight's untyped lines are
# around the oil platforms off Santa Barbara and Long Beach, but the chart doesn't say what they carry, so the app calls
# them pipelines.
PIPE_LAYER = "enc_approach/MapServer/119"
PIPE_KINDS = ("sewer", "intake", "oil", "pipe")
PIPE_RANGE = (100, 200)   # unique pipe lines in the box (141 on Dec 11, 2026)
PIPE_EPS = 9e-5           # simplify to about 10 m


def pipe_kind(a):
    cat = {c.strip() for c in str(a.get("CATPIP") or "").split(",") if c.strip()}
    prod = {c.strip() for c in str(a.get("PRODCT") or "").split(",") if c.strip()}
    if cat & {"2", "4"}: return "sewer"
    if "3" in cat: return "intake"
    if prod & {"1", "2"}: return "oil"
    return "pipe"


def _km(p, q):   # (lat, lon) points
    kx = 111.32 * math.cos(math.radians((p[0] + q[0]) / 2))
    return math.hypot((p[0] - q[0]) * 110.95, (p[1] - q[1]) * kx)


def pipes_build(feats, depth):
    """NOAA's answer -> pipes.json. depth(lat, lon): meters, positive down (the chart's depth grid)."""
    lines = []
    for f in feats:
        a = {k.upper().split(".")[-1]: v for k, v in f["attributes"].items()}
        for path in (f.get("geometry") or {}).get("paths", []):
            pts = [(round(p[1], 5), round(p[0], 5)) for p in path]
            if len(pts) < 2 or not any(BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2] for la, lo in pts): continue
            ends = (pts[0], pts[-1])
            if any(min(_km(ends[0], e[0]) + _km(ends[1], e[1]), _km(ends[0], e[1]) + _km(ends[1], e[0])) < 0.02 for e in (l["ends"] for l in lines)): continue
            lines.append({"kind": pipe_kind(a), "pts": pts, "ends": ends, "km": sum(_km(pts[i], pts[i + 1]) for i in range(len(pts) - 1)),
                          "note": text(a.get("INFORM"))[:160]})
    # pieces of one pipe touch end to end: they share its length and its far end
    group = list(range(len(lines)))
    def root(i):
        while group[i] != i: group[i] = group[group[i]]; i = group[i]
        return i
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            if lines[i]["kind"] == lines[j]["kind"] and min(_km(x, y) for x in lines[i]["ends"] for y in lines[j]["ends"]) < 0.03:
                group[root(i)] = root(j)
    total, deep = {}, {}
    for i, l in enumerate(lines):
        g = root(i); total[g] = total.get(g, 0) + l["km"]
        deep[g] = max([deep.get(g, 0.0)] + [depth(la, lo) for la, lo in l["ends"]])
    out, counts = [], {}
    for i, l in enumerate(lines):
        g = root(i); m = deep[g]
        ft = int(round(m * 3.28084 / 10) * 10) if m > 1 else None
        pts = [[la, lo] for lo, la in rdp([(lo, la) for la, lo in l["pts"]], PIPE_EPS)]
        out.append([l["kind"], round(total[g] / 1.609344, 2), ft, l["note"], pts])
        counts[l["kind"]] = counts.get(l["kind"], 0) + 1
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
            "source": "NOAA Office of Coast Survey electronic charts (ENC Direct to GIS), approach charts, submarine pipelines",
            "note": "Charted pipes. Not for navigation.", "counts": counts, "pipes": out}


def pipes_check(d):
    """What's wrong with a pipes.json, if anything (empty: fine to publish)."""
    p = d.get("pipes") or []; probs = []
    if not PIPE_RANGE[0] <= len(p) <= PIPE_RANGE[1]: probs.append(f"{len(p)} pipe lines, expected {PIPE_RANGE[0]} to {PIPE_RANGE[1]}")
    for k, row in enumerate(p):
        kind, mi, ft, note, pts = row
        if kind not in PIPE_KINDS: probs.append(f"pipe {k}: unknown type {kind!r}")
        if len(pts) < 2: probs.append(f"pipe {k}: fewer than 2 points")
        if not any(BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2] for la, lo in pts): probs.append(f"pipe {k}: outside the chart's box")
        if not (isinstance(mi, (int, float)) and 0 < mi < 100): probs.append(f"pipe {k}: length {mi} miles")
    return probs


def pipes():
    import numpy as np
    from big_cfg import bil, LAT0, LAT1, LON0, LON1
    grid = np.load("b_depth.npy")   # meters, positive down, 0 on land (make_base.py)
    def depth(la, lo):
        return float(bil(grid, la, lo)) if LAT0 <= la < LAT1 and LON0 <= lo < LON1 else 0.0
    d = pipes_build(query(PIPE_LAYER, BOX), depth)
    probs = pipes_check(d)
    if probs: raise SystemExit("pipes.json not written: " + "; ".join(probs[:5]))
    return d


def main():
    if sys.argv[1:] == ["pipes"]:
        p = pipes(); json.dump(p, open(os.path.join(OUT, "pipes.json"), "w"), separators=(",", ":"))
        print("pipes.json", p["counts"], os.path.getsize(os.path.join(OUT, "pipes.json")), "bytes"); return
    s = structure(); json.dump(s, open(os.path.join(OUT, "structure.json"), "w"), separators=(",", ":"))
    print("structure.json", s["counts"], os.path.getsize(os.path.join(OUT, "structure.json")), "bytes")
    k = blocks(); json.dump(k, open(os.path.join(OUT, "blocks.json"), "w"), separators=(",", ":"))
    print("blocks.json", len(k["blocks"]), "blocks,", os.path.getsize(os.path.join(OUT, "blocks.json")), "bytes")
    m = mpas(); json.dump(m, open(os.path.join(OUT, "mpa.json"), "w"), separators=(",", ":"))
    print("mpa.json", len(m["areas"]), "areas,", os.path.getsize(os.path.join(OUT, "mpa.json")), "bytes")
    p = pipes(); json.dump(p, open(os.path.join(OUT, "pipes.json"), "w"), separators=(",", ":"))
    print("pipes.json", p["counts"], os.path.getsize(os.path.join(OUT, "pipes.json")), "bytes")


if __name__ == "__main__":
    main()
