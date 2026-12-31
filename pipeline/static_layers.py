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
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)

BOX = (-120.8, 30.2, -115.7, 34.6)        # lon0, lat0, lon1, lat1: the chart since v0.18, Point Conception and San Miguel
                                          # (it was 119.8 W, 33.9 N; NOAA charts and CDFW stop at the border)
ENC = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
MPA = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds582_fpu/FeatureServer/0/query"
BLOCKS = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds3204_fpu/FeatureServer/0/query"
OUT = "../web/data"
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
HARBOR = [
    ("enc_harbour", "Harbor.Wreck_point", "wreck"),
    ("enc_harbour", "Harbor.Wreck_area", "wreck"),
    ("enc_harbour", "Harbor.Obstruction_point", "obstruction"),
    ("enc_harbour", "Harbor.Obstruction_area", "obstruction"),
    ("enc_berthing", "Berthing.Wreck_point", "wreck"),
]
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


def harbor_layer(service, name):
    # ENC renumbers layers. Never silently substitute a different feature.
    found = [r["id"] for r in get(f"{ENC}/{service}/MapServer", {"f": "json"})["layers"]
             if r.get("name", "").casefold() == name.casefold()]
    if len(found) != 1:
        raise ValueError(f"Missing or ambiguous NOAA layer: {name}")
    return f"{service}/MapServer/{found[0]}"


def meters(a, b):
    return 111195 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


def meta(row):
    if len(row) == 6:
        row.append({})
    return row[6]


def add_mark(rows, row, harbor):
    t, la, lo, name, depth, info = row
    # Same chart category, larger-scale chart first. Carry over the most
    # restrictive wreck warning even when the smaller chart supplies it.
    for r in rows:
        if r[0][:1] != t[:1] or abs(r[1]-la) >= .0004 or abs(r[2]-lo) >= .00046:
            continue
        if (harbor or (len(r) > 6 and r[6].get("harbor"))) and meters(r[1:3], row[1:3]) > 40:
            continue
        if name and not r[3]:
            r[3] = name
        if depth is not None and (r[4] is None or (len(r) > 6 and depth < r[4])):
            r[4] = depth
        if t == "wreck!" or (t == r[0] == "wreck" and "above water" in info):
            r[0], r[5] = t, info
        if not harbor and len(r) > 6:
            r[6].pop("harbor", None)
        return
    if harbor:
        meta(row)["harbor"] = True
    rows.append(row)


def preserve_plan(rows, previous):
    # The more detailed chart supplies the visible mark. Keep the prior
    # planner order and original search terms, never a newly found hazard.
    for row in rows:
        if row[0] not in ("wreck", "reef"):
            continue
        old = [(meters(row[1:3], r[1:3]), i, r) for i, r in enumerate(previous)
               if r[0] == row[0] and abs(r[1]-row[1]) < .0004 and abs(r[2]-row[2]) < .00046]
        if old:
            _, i, r = min(old)
            meta(row)["plan"] = [i, r[3]]
        elif row[0] == "wreck" or not any(meters(row[1:3], p) < 40 for p in (
                (33.72329, -118.35145), (33.71978, -118.3433),
                (32.76812, -117.27364), (32.77579, -117.27563))):
            meta(row)["displayOnly"] = True


def named_marks(rows, data):
    for item in data["reefs"] + data["wrecks"]:
        name, point, source = item["name"], item["point"], item.get("source", "state")
        kind = item.get("kind", "reef")
        candidates = sorted((meters(point, r[1:3]), i) for i, r in enumerate(rows)
                            if r[0] == kind and meters(point, r[1:3]) <= 60)
        if not candidates and source == "usgs":
            rows.append(["wreck", *point, name, None, "wreck", {"source": source, "displayOnly": True}])
            continue
        if not candidates or (len(candidates) > 1 and candidates[0][0] == candidates[1][0]):
            raise ValueError(f"Missing or ambiguous chart match for {name}")
        primary = rows[candidates[0][1]]
        if primary[3] and primary[3] != name:
            raise ValueError(f"Conflicting chart names for {name}")
        primary[3] = name
        meta(primary)["source"] = source
        if "symbol" in item:
            meta(primary)["symbol"] = item["symbol"]
        # Other anchors are NOAA centers matched to state points or
        # containing polygons in the reviewed harbor and coastal charts.
        for pos in item.get("other", []):
            near = [r for r in rows if r[0] == kind and meters(pos, r[1:3]) <= 40]
            if not near:
                continue
            r = min(near, key=lambda row: meters(pos, row[1:3]))
            if r is not primary and not r[3]:
                r[3] = name
                meta(r).update(source=source, secondary=True)

    obstructions = [r for r in rows if r[0] in ("obstruction", "foul", "reef")]
    for pile in data["piles"]:
        point, name = pile["point"], pile["name"]
        near = min(obstructions, key=lambda r: meters(point, r[1:3]), default=None)
        if near and meters(point, near[1:3]) <= 45:
            if not near[3]:
                near[3] = name
                meta(near).update(source="study", secondary=True)
            continue
        rows.append(["obstruction", *point, name, None, "reef pile", {"source": "study"}])


def write_structure(path, chart):
    def wrecks(data):
        return sum(r[0] in ("wreck", "wreck!") for r in data["items"])
    if os.path.exists(path):
        with open(path, encoding="utf8") as f:
            if wrecks(chart) * 10 < wrecks(json.load(f)) * 9:
                raise ValueError("More than 10% of wrecks missing, keeping previous chart")
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=os.path.dirname(path), delete=False) as f:
        json.dump(chart, f, separators=(",", ":"))
    os.replace(f.name, path)



def structure():
    items, previous = [], []
    layers = [(harbor_layer(service, name), kind) for service, name, kind in HARBOR]
    for layer, kind in layers + LAYERS:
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
            row = [t, round(la, 5), round(lo, 5), name, dft, info]
            harbor = (layer, kind) in layers
            if not harbor and t in ("wreck", "wreck!", "reef"):
                add_mark(previous, row[:], False)
            add_mark(items, row, harbor)
        print(f"{layer}: {len(feats)} features")
    with open(os.path.join(os.path.dirname(__file__), "reef_names.json"), encoding="utf8") as f:
        named_marks(items, json.load(f))
    preserve_plan(items, previous)
    counts = {}
    for r in items: counts[r[0]] = counts.get(r[0], 0) + 1
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "source": "NOAA Office of Coast Survey electronic charts (ENC Direct to GIS)",
            "note": "Charted features. Not for navigation.", "counts": counts, "items": items}


# What each area with its own limits allows, in plain words. Read Dec 22, 2026 on CDFW's page for the area and in 14 CCR 632(b); the
# federal Anacapa area in 15 CFR 922.73(b). A no-take area needs no line. An area not listed keeps the generic "check the CDFW rules".
# Special closures limit where boats may go (seabirds, seals and sea lions) as well as what may be caught. CDFW's summary page for
# Anacapa leaves out that its closure is only the north side of West Anacapa: the regulation, 632(b)(111), has it.
# 632 counts salmon and swordfish as finfish, and as pelagic finfish, but 28.90 lets nobody spear them, and 632(a) applies in addition to it. Its squid is market squid. (Dec 28, 2026, CDFW's 2026 booklet.)
_SPEAR = "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; no hook and line"
_LOBSTER = "limited take: lobster and pelagic fish only; no calico or sand bass, bottom fish or white seabass"
_OFFSHORE = "limited take: pelagic fish by hook and line or spear (no salmon or swordfish by spear), white seabass by spear only, market squid by dip net; no calico or sand bass, no bottom fish"
_HOOK = "limited take: fish by hook and line or spear (no salmon or swordfish by spear), plus lobster and urchin; nothing else may be taken"
AREA_RULES = {
    "Anacapa Island Special Closure": "special closure: no entry Jan 1–Oct 31 on the north side of West Anacapa, from Portuguese Rock to Frenchy’s Cove, out to 120 ft of water "
                                      "(brown pelicans); no nets or traps in water under 20 ft around the island; check the CDFW rules",
    "San Miguel Island Special Closure": "special closure: boats must stay at least 300 yards off this shore (100 yards Mar 15–Apr 30 and Oct 1–Dec 15); "
                                         "landing, anchoring and speed limits also apply; check the CDFW rules",
    "Kashtayit SMCA": "limited take: fish and most invertebrates under normal rules; no rock scallops or mussels",
    "Naples SMCA": _SPEAR,
    "Painted Cave SMCA": _LOBSTER,
    "Anacapa Island SMCA": _LOBSTER,
    "Anacapa Island FMCA": _LOBSTER,
    "Point Dume SMCA": _SPEAR,
    "Abalone Cove SMCA": "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; market squid by dip net; no hook and line",
    "Arrow Point to Lion Head Point SMCA": "limited take: normal fishing rules, but no lobster, squid or other invertebrates",
    "Blue Cavern Offshore SMCA": _OFFSHORE,
    "Lover's Cove SMCA": "limited take: hook and line from the Cabrillo Mole only; no fishing from boats",
    "Farnsworth Onshore SMCA": "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; marlin, tuna and dorado by trolling; market squid by dip net; no other hook and line",
    "Farnsworth Offshore SMCA": _OFFSHORE,
    "Cat Harbor SMCA": "limited take: fish by hook and line or spear (no salmon or swordfish by spear), market squid by hook and line, plus lobster and urchin; nothing else may be taken",
    "Bolsa Bay SMCA": "limited take: finfish by hook and line from shore in marked areas only; no boats, swimming, wading or diving; closed 8 p.m. to 6 a.m.",
    "Upper Newport Bay SMCA": "limited take: fish by hook and line from shore only; no fishing from boats",
    "Crystal Cove SMCA": _HOOK,
    "Dana Point SMCA": _HOOK,
    "Swami's SMCA": "limited take: hook and line from shore only; white seabass and pelagic fish other than salmon and swordfish by spear; no hook and line from boats",
    "San Dieguito Lagoon SMCA": "limited take: finfish by hook and line from shore only; no boats, swimming, wading or diving; closed 8 p.m. to 5 a.m.; the reserve’s shoreline is currently closed to the public",
    "San Diego-Scripps Coastal SMCA": "limited take: only anchovy, sardine, Pacific mackerel and jack mackerel, by hook and line",
    "South La Jolla SMCA": "limited take: pelagic fish by hook and line only; no calico or sand bass, bottom fish or white seabass, no spearfishing",
    "Tijuana River Mouth SMCA": "limited take: only anchovy, sardine, Pacific mackerel and jack mackerel, by hand-held dip net; no hook and line",
}


def area_rule(name, ty):
    if ty in ("SMR", "FMR") or "No-Take" in ty: return "no fishing of any kind"
    if name in AREA_RULES: return AREA_RULES[name]
    if "Special Closure" in ty: return "special closure: boats may be kept out, all year or by season; check the CDFW rules"
    return "limited take: check the CDFW rules for what's allowed"


def mpas():
    d = get(MPA, {"where": "1=1", "geometry": ",".join(map(str, BOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                  "outFields": "NAME,FULLNAME,Type,SHORTNAME", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": 0.0002, "f": "json"})
    out = []
    for f in d["features"]:
        a = f["attributes"]; ty = a.get("Type") or ""
        rule = area_rule(a.get("NAME"), ty)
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


# ---------- outfall positions (v0.26.0, Kyle's request of Dec 11, 2026: "correct the outfall positions ... starting with Dana Point") ----------
# NOAA's chart misplaces some sewer outfalls and leaves two out, and a permit's coordinates can be off too (Dana Point's outlet
# in its permit is 305 m west of the pipe). So each large outfall in U.S. waters was checked against the pipe's own ridge on the
# USGS 1 m seafloor survey, in the depth tiles the app draws its relief from (web/tiles/usgs): the straightest ridge line out
# from the shore start, then NOAA's line, the permit's coordinates and the agency's published length and depths compared.
#   keep:    NOAA's line sits on the ridge (within about 20 m): the name and the check are added
#   name:    NOAA's line, not confirmed (no ridge shows, or the survey there is too coarse): only the name is added
#   move:    NOAA's lines, shifted de/dn meters east/north onto the ridge
#   replace: NOAA's line dropped; drawn along the ridge instead ("lines")
#   add:     not on NOAA's chart; drawn from the survey and the agency's records
# "at" picks NOAA's pieces, one per point: the piece with an end within 40 m of it. "box" (south, west, north, east) picks every
# piece wholly inside it, n of them. A piece that isn't there (NOAA changed its chart) stops the build: the entry needs a look.
# "c": the position was checked on the survey (tools/test_pipes.py measures the ridge under each such line).
_SURVEY = "From NOAA's nautical chart; it sits on the pipe's ridge on the USGS seafloor survey."
OUTFALLS = [
    dict(id="san-juan-creek", act="replace", at=[(33.43432, -117.69467)], c=1, name="San Juan Creek sewer pipe",
         owner="South Orange County Wastewater Authority", permit="NPDES CA0107417",
         lines=[[(33.46164, -117.68244), (33.43471, -117.69525)]],
         how="Drawn along the pipe's ridge on the USGS seafloor survey, 10,550 ft out from Doheny State Beach as its discharge permit says. NOAA's chart has it up to 480 m east."),
    dict(id="aliso-creek", act="keep", at=[(33.49578, -117.77281)], c=1, name="Aliso Creek sewer pipe",
         owner="South Orange County Wastewater Authority", permit="NPDES CA0107611", how=_SURVEY),
    dict(id="san-elijo", act="replace", at=[(33.00814, -117.29226)], c=1, name="San Elijo sewer pipe",
         owner="San Elijo Joint Powers Authority", permit="NPDES CA0107999",
         lines=[[(33.00993, -117.27959), (33.00573, -117.30520)]],
         how="Drawn along the pipe's ridge on the USGS seafloor survey, out to the end of its diffuser: 8,000 ft and 148 ft deep, as its discharge permit says. NOAA's chart stops 0.8 miles short."),
    dict(id="encina", act="replace", at=[(33.11124, -117.34493)], c=1, name="Encina sewer pipe",
         owner="Encina Wastewater Authority", permit="NPDES CA0107395",
         lines=[[(33.11514, -117.32500), (33.10965, -117.34962)]],
         how="Drawn along the pipe's ridge on the USGS seafloor survey, 7,800 ft long as the Encina Wastewater Authority gives it. NOAA's chart is about 50 m north and 470 m short."),
    dict(id="oceanside", act="add", c=1, name="Oceanside sewer pipe", owner="City of Oceanside", permit="NPDES CA0107433",
         lines=[[(33.17753, -117.37089), (33.16262, -117.39128)]],
         how="Not on NOAA's chart. Drawn along the pipe's ridge on the USGS seafloor survey, from the beach to the outlet in its discharge permit."),
    dict(id="point-loma", act="keep", box=(32.645, -117.335, 32.690, -117.240), n=3, c=1, name="Point Loma sewer pipe",
         owner="City of San Diego", permit="NPDES CA0107409",
         how="From NOAA's nautical chart; it sits on the pipe's ridge on the USGS seafloor survey where the survey shows it, the first 2 miles and the diffuser legs."),
    dict(id="south-bay", act="add", c=1, name="South Bay sewer pipe",
         owner="City of San Diego and the International Boundary and Water Commission", permit="NPDES CA0109045",
         lines=[[(32.53907, -117.16820), (32.53764, -117.18347)], [(32.53764, -117.18347), (32.54275, -117.18567)], [(32.53764, -117.18347), (32.53221, -117.18403)]],
         how="Not on NOAA's chart. From the manhole positions and diffuser legs in the City of San Diego's 2024 inspection report; it sits on the pipe's ridge on the USGS seafloor survey. The 3.6-mile tunnel to shore runs deep under the seabed and isn't drawn."),
    dict(id="orange-county", act="keep", at=[(33.57590, -118.00900)], c=1, name="Orange County sewer pipe",
         owner="Orange County Sanitation District", permit="NPDES CA0110604", how=_SURVEY),
    dict(id="orange-county-78", act="name", at=[(33.61487, -117.97430)], name="Orange County 78-inch sewer pipe",
         owner="Orange County Sanitation District", permit="NPDES CA0110604",
         how="From NOAA's nautical chart; no ridge shows on the seafloor survey here."),
    dict(id="whites-point", act="move", box=(33.685, -118.345, 33.722, -118.312), n=6, de=-70, dn=5, c=1, name="Whites Point sewer pipe",
         owner="Los Angeles County Sanitation Districts", permit="NPDES CA0053813",
         how="NOAA's chart lines, moved 70 m west onto the pipes' ridges on the USGS seafloor survey."),
    dict(id="hyperion-5", act="keep", at=[(33.92482, -118.43444), (33.90050, -118.52732), (33.91938, -118.52856)], c=1, name="Hyperion 5-mile sewer pipe",
         owner="City of Los Angeles", permit="NPDES CA0109991", how=_SURVEY),
    dict(id="hyperion-1", act="keep", at=[(33.91811, -118.44768)], c=1, name="Hyperion 1-mile sewer pipe",
         owner="City of Los Angeles", permit="NPDES CA0109991", how=_SURVEY),
    dict(id="hyperion-7", act="name", at=[(33.92840, -118.43613), (33.92682, -118.55308)], name="Hyperion 7-mile pipe",
         owner="City of Los Angeles", permit="NPDES CA0109991", how="From NOAA's nautical chart; no ridge shows on the seafloor survey here."),
    dict(id="oxnard", act="keep", at=[(34.12526, -119.19851)], c=1, name="Oxnard sewer pipe", owner="City of Oxnard", permit="NPDES CA0054097", how=_SURVEY),
    # Santa Barbara Channel (v0.26.1): north of the app's survey tiles, so checked on the same 1 m USGS survey read straight from
    # NOAA's copy (pipeline/usgs_depth.py's files). Goleta's ridge runs 165 degrees from the beach; NOAA's line is 9 degrees off.
    # The three small pipes show no ridge, and their permits put the outlet 550 to 1,700 ft from NOAA's ends.
    dict(id="goleta", act="replace", at=[(34.40211, -119.82837)], c=1, name="Goleta sewer pipe", owner="Goleta Sanitary District", permit="NPDES CA0048160",
         lines=[[(34.41668, -119.82994), (34.40147, -119.82507)]],
         how="Drawn along the pipe's ridge on the USGS seafloor survey, out to the outlet in its discharge permit. NOAA's chart has its end about 270 m west."),
    dict(id="santa-barbara", act="keep", at=[(34.39673, -119.66572)], c=1, name="Santa Barbara sewer pipe", owner="City of Santa Barbara", permit="NPDES CA0048143", how=_SURVEY),
    dict(id="montecito", act="name", at=[(34.41183, -119.64243)], name="Montecito sewer pipe", owner="Montecito Sanitary District", permit="NPDES CA0047899",
         how="From NOAA's nautical chart. Not confirmed: no ridge shows on the seafloor survey, and the discharge permit puts the outlet about 1,700 ft west of this line's end."),
    dict(id="summerland", act="name", at=[(34.41565, -119.59802)], name="Summerland sewer pipe", owner="Summerland Sanitary District", permit="NPDES CA0048054",
         how="From NOAA's nautical chart. Not confirmed: no ridge shows on the seafloor survey, and the discharge permit puts the outlet about 550 ft northeast of this line's end."),
    dict(id="carpinteria", act="name", at=[(34.38838, -119.52368)], name="Carpinteria sewer pipe", owner="Carpinteria Sanitary District", permit="NPDES CA0047364",
         how="From NOAA's nautical chart. Not confirmed: no ridge shows on the seafloor survey, and the discharge permit puts the outlet about 600 ft east of this line's end."),
]


def _xy(p, la0):   # (lat, lon) -> km east, north of a nearby origin latitude
    return p[1] * 111.32 * math.cos(math.radians(la0)), p[0] * 110.95


def _seg_km(p, a, b):   # distance from point p to segment a-b, km
    la0 = p[0]; (px, py), (ax, ay), (bx, by) = _xy(p, la0), _xy(a, la0), _xy(b, la0)
    dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _along(pts, step_km=0.04):   # the line's vertices plus points every ~40 m between them
    out = []
    for i in range(len(pts) - 1):
        n = max(1, int(_km(pts[i], pts[i + 1]) / step_km))
        out += [(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k / n, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k / n) for k in range(n)]
    return out + [pts[-1]]


def drop_covered(lines, tol_km=0.025):
    """One count per pipe: NOAA repeats some pipes as overlapping pieces with different ends (Point Loma whole and in two
    halves). Longest first, a piece every point of which lies within 25 m of a piece already kept is dropped."""
    kept = []
    for l in sorted(lines, key=lambda l: -l["km"]):
        if not any(all(min(_seg_km(p, k["pts"][j], k["pts"][j + 1]) for j in range(len(k["pts"]) - 1)) < tol_km for p in _along(l["pts"]))
                   for k in kept if k["kind"] == l["kind"]):
            kept.append(l)
    return [l for l in lines if any(l is k for k in kept)]


def _line(kind, pts, meta):
    pts = [tuple(p) for p in pts]
    return {"kind": kind, "pts": pts, "ends": (pts[0], pts[-1]), "km": sum(_km(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), "note": "", "meta": meta}


def apply_outfalls(lines, outfalls):
    """Apply the outfall table (see OUTFALLS) to NOAA's lines. Returns (lines, problems): an entry whose pieces aren't found
    as listed is left out and named in problems."""
    probs, drop, add = [], set(), []
    for e in outfalls:
        meta = {"n": e["name"], "o": e["owner"], "p": e["permit"], "h": e["how"]}
        if e.get("c"): meta["c"] = 1
        hit = []
        for q in e.get("at", []):
            c = [i for i, l in enumerate(lines) if i not in drop and min(_km(q, l["pts"][0]), _km(q, l["pts"][-1])) < 0.04]
            if len(c) != 1: probs.append(f"outfall {e['id']}: {len(c)} chart pieces end near {q}, expected 1"); hit = None; break
            hit += c
        if hit is not None and "box" in e:
            s, w, n, ea = e["box"]
            c = [i for i, l in enumerate(lines) if i not in drop and all(s <= la <= n and w <= lo <= ea for la, lo in l["pts"])]
            if len(c) != e["n"]: probs.append(f"outfall {e['id']}: {len(c)} chart pieces in its box, expected {e['n']}"); hit = None
            else: hit = c
        if hit is None: continue
        if e["act"] in ("keep", "name", "move"):
            for i in hit:
                lines[i]["meta"] = meta
                if e["act"] == "move":
                    la0 = lines[i]["pts"][0][0]; dla = e["dn"] / 110950.0; dlo = e["de"] / (111320.0 * math.cos(math.radians(la0)))
                    lines[i]["pts"] = [(round(la + dla, 5), round(lo + dlo, 5)) for la, lo in lines[i]["pts"]]
                    lines[i]["ends"] = (lines[i]["pts"][0], lines[i]["pts"][-1])
        if e["act"] == "replace": drop |= set(hit)
        if e["act"] in ("replace", "add"): add += [_line("sewer", pl, meta) for pl in e["lines"]]
    return [l for i, l in enumerate(lines) if i not in drop] + add, probs


def pipes_build(feats, depth, outfalls=()):
    """NOAA's answer -> pipes.json. depth(lat, lon): meters, positive down. outfalls: the outfall table (OUTFALLS)."""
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
    lines = drop_covered(lines)
    lines, missing = apply_outfalls(lines, outfalls)
    # pieces of one pipe touch: they share its length and its far end. An end on the other piece's end, or (v0.26.0) on any of
    # its corners, as diffuser legs meet a pipe's end in the middle of their line
    group = list(range(len(lines)))
    def root(i):
        while group[i] != i: group[i] = group[group[i]]; i = group[i]
        return i
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            if lines[i]["kind"] == lines[j]["kind"] and min(min(_km(x, y) for x in lines[i]["ends"] for y in lines[j]["pts"]),
                                                            min(_km(x, y) for x in lines[j]["ends"] for y in lines[i]["pts"])) < 0.03:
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
        out.append([l["kind"], round(total[g] / 1.609344, 2), ft, l["note"], pts] + ([l["meta"]] if l.get("meta") else []))
        counts[l["kind"]] = counts.get(l["kind"], 0) + 1
    d = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
         "source": "NOAA Office of Coast Survey electronic charts (ENC Direct to GIS), approach charts, submarine pipelines"
                   + ("; outfall positions checked against the USGS CoNED seafloor survey, with State Water Board discharge permits and the City of San Diego's 2024 South Bay outfall inspection report" if outfalls else ""),
         "note": "Charted pipes. Not for navigation.", "counts": counts, "pipes": out}
    if missing: d["missing"] = missing
    return d


def pipes_check(d):
    """What's wrong with a pipes.json, if anything (empty: fine to publish)."""
    p = d.get("pipes") or []; probs = list(d.get("missing") or [])
    if not PIPE_RANGE[0] <= len(p) <= PIPE_RANGE[1]: probs.append(f"{len(p)} pipe lines, expected {PIPE_RANGE[0]} to {PIPE_RANGE[1]}")
    for k, row in enumerate(p):
        kind, mi, ft, note, pts = row[:5]
        if kind not in PIPE_KINDS: probs.append(f"pipe {k}: unknown type {kind!r}")
        if len(pts) < 2: probs.append(f"pipe {k}: fewer than 2 points")
        if not any(BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2] for la, lo in pts): probs.append(f"pipe {k}: outside the chart's box")
        if not (isinstance(mi, (int, float)) and 0 < mi < 100): probs.append(f"pipe {k}: length {mi} miles")
        if len(row) > 6 or (len(row) == 6 and not (isinstance(row[5], dict) and all(isinstance(row[5].get(x), str) and row[5][x] for x in "noph"))):
            probs.append(f"pipe {k}: its outfall record needs a name, operator, permit and how its position was found")
    return probs


# ---------- the app's own survey depth tiles (pipeline/usgs_depth.py): far-end depths, and the outfall checks ----------
TILES15 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "tiles", "usgs", "15")
_tiles = {}


def survey_tile(x, y):
    """One zoom-15 tile of the USGS 1 m survey blend as elevations in meters (256 x 256, NaN = no data), or None."""
    if (x, y) not in _tiles:
        import numpy as np, zlib
        p = os.path.join(TILES15, str(x), f"{y}.bin"); g = None
        if os.path.exists(p):
            b = open(p, "rb").read()
            if b[:4] == b"SFD1":
                d = np.frombuffer(zlib.decompress(b[4:]), "<i2").astype(np.int64).reshape(258, 258)
                q = d.copy(); q[:, 0] = np.cumsum(d[:, 0]); q = np.cumsum(q, axis=1); q = (q + 32768) % 65536 - 32768
                g = q.astype(float) / 4.0; g[q == -32768] = np.nan; g = g[1:257, 1:257]
        _tiles[(x, y)] = g
    return _tiles[(x, y)]


def survey_px(la, lo):   # zoom-15 global pixel (x, y) of a point, Web Mercator
    n = 2 ** 15 * 256
    return (lo + 180) / 360 * n, (1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n


def survey_depth(la, lo, r=3):
    """Depth in meters (positive down) from the survey tiles: the median within about 12 m. None: no tile or no water there."""
    import numpy as np
    x, y = survey_px(la, lo); vals = []
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            X, Y = int(x) + dx, int(y) + dy; t = survey_tile(X // 256, Y // 256)
            if t is not None and np.isfinite(t[Y % 256, X % 256]): vals.append(t[Y % 256, X % 256])
    if len(vals) < (2 * r + 1) ** 2 // 2: return None
    z = float(np.median(vals)); return -z if z < 0 else 0.0


def pipes():
    import numpy as np
    from big_cfg import bil, LAT0, LAT1, LON0, LON1
    grid = np.load("b_depth.npy")   # meters, positive down, 0 on land (make_base.py)
    def depth(la, lo):   # the survey tiles where they exist (1 m survey, U.S. waters to ~400 ft), else NOAA's depth grid
        s = survey_depth(la, lo)
        if s is not None: return s
        return float(bil(grid, la, lo)) if LAT0 <= la < LAT1 and LON0 <= lo < LON1 else 0.0
    d = pipes_build(query(PIPE_LAYER, BOX), depth, OUTFALLS)
    probs = pipes_check(d)
    if probs: raise SystemExit("pipes.json not written: " + "; ".join(probs[:5]))
    return d


def main():
    if sys.argv[1:] == ["pipes"]:
        p = pipes(); json.dump(p, open(os.path.join(OUT, "pipes.json"), "w"), separators=(",", ":"))
        print("pipes.json", p["counts"], os.path.getsize(os.path.join(OUT, "pipes.json")), "bytes"); return
    s = structure(); write_structure(os.path.join(OUT, "structure.json"), s)
    print("structure.json", s["counts"], os.path.getsize(os.path.join(OUT, "structure.json")), "bytes")
    k = blocks(); json.dump(k, open(os.path.join(OUT, "blocks.json"), "w"), separators=(",", ":"))
    print("blocks.json", len(k["blocks"]), "blocks,", os.path.getsize(os.path.join(OUT, "blocks.json")), "bytes")
    m = mpas(); json.dump(m, open(os.path.join(OUT, "mpa.json"), "w"), separators=(",", ":"))
    print("mpa.json", len(m["areas"]), "areas,", os.path.getsize(os.path.join(OUT, "mpa.json")), "bytes")
    p = pipes(); json.dump(p, open(os.path.join(OUT, "pipes.json"), "w"), separators=(",", ":"))
    print("pipes.json", p["counts"], os.path.getsize(os.path.join(OUT, "pipes.json")), "bytes")


if __name__ == "__main__":
    main()
