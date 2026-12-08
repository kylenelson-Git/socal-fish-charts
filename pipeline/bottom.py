"""What's on the bottom, for the app's Bottom type layer (web/data/bottom.json). These change rarely: re-run with static_layers.py.

  pts    NOAA chart bottom samples (sand, mud, gravel, rock, shells and so on) from the coastal, approach and harbor charts,
         then USGS seafloor sediment samples (usSEABED Pacific, Data Series 182: lab-measured sand, mud and gravel shares and
         descriptions of rock and shell, decades of surveys) where no NOAA sample is within about 100 m; a 4th field "u" marks those
  rock   NOAA charted rock areas near shore (mostly ledges that cover and uncover with the tide)
  kelp   NOAA charted kelp beds; kp: the chart's kelp symbols (a few are sea weed or sea grass)
  grass  eelgrass beds: the most ever mapped in each bay (West Coast eelgrass compilation by PMEP and The Nature
         Conservancy, published by CDFW as ds2795), with the bay's name and the latest survey year in it

NOAA charts don't map mussel or clam beds, and neither does anyone else in public data: the app lets anglers tag those on
their own marks instead.

Usage: python3 bottom.py
"""
import csv, datetime as dt, io, json, math, os, time, urllib.request, zipfile
import static_layers
from static_layers import BOX, OUT, query, rdp, text

_get = static_layers.get
def get(url, params, tries=4):   # the map servers drop a connection now and then: try again before giving up
    for k in range(tries):
        try: return _get(url, params)
        except Exception as e:
            if k == tries - 1: raise
            print(f"  retry {k + 1} after {type(e).__name__}: {str(e)[:80]}"); time.sleep(3 * (k + 1))
static_layers.get = get   # static_layers.query looks get up at call time, so its box-splitting queries retry too

EEL = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds2795_fpu/FeatureServer/0/query"
EEL_BOX = (-120.8, 32.5, -117.0, 34.6)   # west to Point Conception since v0.18 (was 119.8 W)
# biggest scale first, so a harbor chart's sample wins over the same sample on a smaller-scale chart
PTS = ["enc_harbour/MapServer/71", "enc_approach/MapServer/75", "enc_coastal/MapServer/56"]
AREAS = ["enc_harbour/MapServer/200", "enc_approach/MapServer/205"]
KELP_PTS = ["enc_harbour/MapServer/74", "enc_approach/MapServer/78", "enc_coastal/MapServer/59"]
KELP_AREAS = ["enc_harbour/MapServer/202", "enc_approach/MapServer/207"]
WORDS = {"sand", "mud", "clay", "silt", "stone", "gravel", "pebbles", "cobbles", "rock", "lava", "boulder", "boulders", "shells", "coral", "weed"}


def attrs(f): return {k.upper().split(".")[-1]: v for k, v in f["attributes"].items()}


class Near:
    """Points already kept, on a grid, to drop repeats of the same feature from charts of different scales."""
    def __init__(self, m): self.m, self.g = m, {}
    def _k(self, la, lo): return (int(la * 111000 / self.m), int(lo * 93000 / self.m))
    def hit(self, la, lo, tag):
        i, j = self._k(la, lo)
        for a in (i - 1, i, i + 1):
            for b in (j - 1, j, j + 1):
                for (pla, plo, ptag) in self.g.get((a, b), ()):
                    if ptag == tag and math.hypot((pla - la) * 111000, (plo - lo) * 93000) < self.m: return True
        return False
    def add(self, la, lo, tag): self.g.setdefault(self._k(la, lo), []).append((la, lo, tag))


def nature(a):
    """'sand,shells' style text, words in the chart's order; NATQUA (fine, coarse, broken...) in front when it's there."""
    nat = [w.strip() for w in text(a.get("NATSUR")).lower().split(",") if w.strip() in WORDS][:3]
    qua = [w.strip() for w in text(a.get("NATQUA")).lower().split(",") if w.strip() and w.strip() != "none"][:1]
    if not nat: return ""
    return (qua[0] + " " if qua else "") + ",".join(nat)


def area_m2(ring):   # ring of [lon, lat]; square meters, about
    a = 0.0
    for i in range(len(ring)): a += ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1]
    return abs(a) / 2 * 111000 * 111000 * math.cos(math.radians(ring[0][1]))


def ring_ll(ring, eps, min_m2=0):
    if min_m2 and area_m2(ring) < min_m2: return None
    r = rdp([[p[0], p[1]] for p in ring], eps)
    return [[round(p[1], 5), round(p[0], 5)] for p in r] if len(r) >= 4 else None


def enc(ring):
    """A ring as whole numbers in 1/100,000 of a degree (about 1 m): the first point, then the step to each next point."""
    out, pa, po = [], 0, 0
    for la, lo in ring:
        a, o = round(la * 1e5), round(lo * 1e5); out += [a - pa, o - po]; pa, po = a, o
    return out


def inside(ring, la, lo):
    c = False
    for i in range(len(ring)):
        (ya, xa), (yb, xb) = ring[i], ring[i - 1]
        if (ya > la) != (yb > la) and lo < (xb - xa) * (la - ya) / (yb - ya) + xa: c = not c
    return c


def centroid(ring): return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def samples():
    out, near = [], Near(40)
    anyn = Near(100)   # any NOAA sample within ~100 m: the USGS samples skip those spots
    for layer in PTS:
        feats = query(layer, BOX); n = 0
        for f in feats:
            g = f["geometry"]
            if "x" not in g: continue
            la, lo = g["y"], g["x"]
            if not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]): continue
            nat = nature(attrs(f))
            if not nat: continue
            tag = nat.split(" ")[-1].split(",")[0]
            if near.hit(la, lo, tag): continue
            near.add(la, lo, tag); anyn.add(la, lo, "any"); out.append([round(la, 5), round(lo, 5), nat]); n += 1
        print(f"{layer}: {len(feats)} samples, {n} kept")
    u = usseabed(anyn); print(f"usSEABED: {len(u)} added")
    return out + u


USSEABED = "https://pubs.usgs.gov/ds/2006/182/data/{}.zip"   # usSEABED Pacific Coast (USGS Data Series 182)
FOLK = {"M": "mud", "sM": "mud,sand", "(g)sM": "mud,sand", "gM": "mud,gravel", "mS": "sand,mud", "(g)mS": "sand,mud", "gmS": "sand,mud,gravel",
        "S": "sand", "(g)S": "sand", "gS": "sand,gravel", "mG": "gravel,mud", "msG": "gravel,sand,mud", "smG": "gravel,sand,mud", "sG": "gravel,sand", "G": "gravel",
        "(g)M": "mud", "Z": "mud", "C": "clay", "H": "rock"}


def usseabed(near):
    """USGS samples near the surface (top 10 cm) inside the box, one per site: lab-measured texture (EXT) first, then the parsed
    descriptions (PRS), which also say rock and shell. Folk's names in the app's words; rock where rock is the sample's main part."""
    def rows(name):
        z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(urllib.request.Request(USSEABED.format(name.lower()), headers=static_layers.UA), timeout=300).read()))   # USGS turns away Python's default agent
        txt = next(n for n in z.namelist() if n.upper().endswith(name.upper() + ".TXT"))
        yield from csv.DictReader(io.TextIOWrapper(z.open(txt), encoding="latin-1"))
    def num(v):
        try: x = float(v)
        except (TypeError, ValueError): return None
        return None if x == -99 else x
    sites, out = {}, []
    for name in ("PAC_EXT", "PAC_PRS"):
        n = 0
        for r in rows(name):
            la, lo, top = num(r.get("Latitude")), num(r.get("Longitude")), num(r.get("SampleTop"))
            if la is None or lo is None or not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]) or (top is not None and top > 0.1): continue
            key = (round(la, 4), round(lo, 4))
            rock = (num(r.get("RockMshp")) or 0) >= 50 or r.get("FolkCode", "").strip() == "H"
            nat = "rock" if rock else FOLK.get(r.get("FolkCode", "").strip())
            if not nat:
                g, sd, m = (num(r.get(k)) for k in ("Gravel", "Sand", "Mud"))
                if sd is None and m is None and g is None: continue
                parts = sorted([(sd or 0, "sand"), (m or 0, "mud"), (g or 0, "gravel")], reverse=True)
                nat = ",".join(w for v, w in parts if v >= 25) or parts[0][1]
            if (r.get("SeabedCls") or "").strip().lower() == "shell" and "shells" not in nat: nat += ",shells"
            if key in sites:
                if name == "PAC_PRS" and nat == "rock": sites[key][2] = "rock"   # a description of rock beats a texture count
                continue
            sites[key] = [round(la, 5), round(lo, 5), nat, "u"]; n += 1
        print(f"usSEABED {name}: {n} sites")
    for p in sites.values():
        if near.hit(p[0], p[1], "any"): continue   # a NOAA sample is already there
        out.append(p)
    return out


def rock_areas():
    out = []
    for layer in AREAS:
        feats = query(layer, BOX); n = 0
        for f in feats:
            nat = nature(attrs(f)) or "rock"
            rings = [r for r in (ring_ll(rg, 0.00003) for rg in f["geometry"].get("rings", [])) if r]
            if not rings: continue
            la, lo = centroid(rings[0])
            if not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]): continue
            if any(inside(o[0][0], la, lo) for o in out): continue   # the approach chart repeating a harbor chart's ledge
            out.append([rings, "boulders" if "boulder" in nat else "rock"]); n += 1
        print(f"{layer}: {len(feats)} areas, {n} kept")
    return out


def kelp():
    areas, pts, near = [], [], Near(60)
    for layer in KELP_AREAS:
        feats = query(layer, BOX)
        for f in feats:
            rings = [r for r in (ring_ll(rg, 0.00004) for rg in f["geometry"].get("rings", [])) if r]
            if rings: areas.append(rings)
        print(f"{layer}: {len(feats)} kelp areas")
    for layer in KELP_PTS:
        feats = query(layer, BOX); n = 0
        for f in feats:
            g = f["geometry"]
            if "x" not in g: continue
            la, lo = g["y"], g["x"]
            if not (BOX[1] <= la <= BOX[3] and BOX[0] <= lo <= BOX[2]): continue
            cat = text(attrs(f).get("CATWED")).lower()
            k = "g" if "grass" in cat else "w" if "weed" in cat else "k"
            if near.hit(la, lo, k): continue
            near.add(la, lo, k); pts.append([round(la, 5), round(lo, 5), k]); n += 1
        print(f"{layer}: {len(feats)} kelp symbols, {n} kept")
    return areas, pts


def eelgrass():
    out, off = [], 0
    while True:
        d = get(EEL, {"where": "1=1", "geometry": ",".join(map(str, EEL_BOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                      "spatialRel": "esriSpatialRelIntersects", "outFields": "EstuaryName,CurrentYear,Acres", "returnGeometry": "true", "outSR": 4326,
                      "geometryPrecision": 6, "maxAllowableOffset": 0.00004, "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID", "f": "json"})
        feats = d.get("features", [])
        for f in feats:
            a = f["attributes"]
            if (a.get("Acres") or 0) < 0.02: continue   # under about 80 square meters: a few plants
            # beds are drawn as outlines when zoomed in close: about 8 m of detail, and patches or holes under ~600 m² left out
            rings = [r for r in (ring_ll(rg, 0.00008, 600) for rg in (f.get("geometry") or {}).get("rings", [])) if r]
            if rings: out.append({"n": (a.get("EstuaryName") or "").strip()[:40], "y": a.get("CurrentYear") or None, "r": rings})
        off += len(feats)
        if not feats or not d.get("exceededTransferLimit"): break
    print(f"eelgrass: {len(out)} beds")
    return out


def main():
    pts = samples(); rock = rock_areas(); kareas, kpts = kelp(); grass = eelgrass()
    counts = {}
    for p in pts:
        k = p[2].split(" ")[-1].split(",")[0] + ("/usgs" if len(p) > 3 else ""); counts[k] = counts.get(k, 0) + 1
    d = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
         "source": {"noaa": "NOAA Office of Coast Survey electronic charts (ENC Direct to GIS): bottom samples, charted rock areas, kelp",
                    "usgs": "USGS usSEABED Pacific Coast offshore surficial-sediment data (Data Series 182): samples marked u",
                    "eelgrass": "West Coast eelgrass maximum observed extent (PMEP / The Nature Conservancy), via CDFW [ds2795]"},
         "note": "Charted bottom samples are old, single grabs: a guide to the bottom, not a survey of it. Not for navigation.",
         "counts": {**counts, "rockAreas": len(rock), "kelpAreas": len(kareas), "kelpSymbols": len(kpts), "eelgrassBeds": len(grass)},
         "enc": "rings: [lat, lon, dlat, dlon, ...] in 1e-5 degrees",
         "pts": pts, "rock": [[[enc(r) for r in rings], t] for rings, t in rock], "kelp": [[enc(r) for r in rings] for rings in kareas], "kp": kpts,
         "grass": [{**g, "r": [enc(r) for r in g["r"]]} for g in grass]}
    path = os.path.join(OUT, "bottom.json"); json.dump(d, open(path, "w"), separators=(",", ":"))
    print("bottom.json", d["counts"], os.path.getsize(path), "bytes")


if __name__ == "__main__":
    main()
