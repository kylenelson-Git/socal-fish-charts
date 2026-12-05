"""Charted structure and marine protected areas for the app. These change rarely: re-run every few months.

  web/data/structure.json  wrecks, obstructions, artificial reefs (fish havens), rocks and bottom samples
                           from NOAA's nautical charts (ENC Direct to GIS)
  web/data/mpa.json        California marine protected areas from CDFW (ds582)

Usage: python3 static_layers.py
"""
import datetime as dt, json, math, os, urllib.parse, urllib.request

BOX = (-119.8, 30.2, -115.7, 33.9)        # lon0, lat0, lon1, lat1 (NOAA charts and CDFW stop at the border)
ENC = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
MPA = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds582_fpu/FeatureServer/0/query"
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


def mpas():
    d = get(MPA, {"where": "1=1", "geometry": ",".join(map(str, BOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                  "outFields": "NAME,FULLNAME,Type,SHORTNAME", "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5, "maxAllowableOffset": 0.0002, "f": "json"})
    out = []
    for f in d["features"]:
        a = f["attributes"]; ty = a.get("Type") or ""
        rule = "no fishing of any kind" if ty in ("SMR", "FMR") or "No-Take" in ty else "limited take: check the CDFW rules for what's allowed"
        out.append({"name": a.get("NAME"), "full": a.get("FULLNAME"), "type": ty, "noTake": rule.startswith("no fishing"), "rule": rule,
                    "rings": [[[round(p[1], 5), round(p[0], 5)] for p in ring] for ring in f["geometry"]["rings"]]})
    return {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"), "source": "California Department of Fish and Wildlife, Marine Protected Areas [ds582]",
            "note": "Not legal boundaries. Regulations: wildlife.ca.gov/Conservation/Marine/MPAs", "areas": out}


def main():
    s = structure(); json.dump(s, open(os.path.join(OUT, "structure.json"), "w"), separators=(",", ":"))
    print("structure.json", s["counts"], os.path.getsize(os.path.join(OUT, "structure.json")), "bytes")
    m = mpas(); json.dump(m, open(os.path.join(OUT, "mpa.json"), "w"), separators=(",", ":"))
    print("mpa.json", len(m["areas"]), "areas,", os.path.getsize(os.path.join(OUT, "mpa.json")), "bytes")


if __name__ == "__main__":
    main()
