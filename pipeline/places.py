"""Town and pier names along the coast for the map (web/data/places.json). Changes rarely: re-run by hand and commit the output.

Towns: positions from NOAA's nautical charts (ENC Direct, the "built-up area" features), keeping the coastal ones by name.
Mexico isn't in NOAA's charts, so its coastal towns are listed here with positions good to about a kilometer.
Piers: the public fishing piers by name, each placed on the charted pier it belongs to: NOAA's charts draw every pier but
name few, so each name below starts from an approximate position and moves to the middle of the longest charted pier within
500 m (and stays put, flagged, where none is charted).

Ranks: 1 = shown from zoom 8 (big or landmark towns), 2 = from zoom 10; piers from zoom 11.
Usage: python3 places.py
"""
import datetime as dt, json, math, urllib.parse, urllib.request
import polite; polite.install()   # Dec 13, 2026: our user agent with the contact on every NOAA request, one at a time per host

ENC = "https://encdirect.noaa.gov/arcgis/rest/services/encdirect"
BOX = "-120.8,29.9,-115.4,34.6"   # the app's bounds (west, south, east, north): Point Conception since v0.18
OUT = "../web/data/places.json"
RANK1 = {"Santa Barbara", "Ventura", "Oxnard", "Malibu", "Santa Monica", "Redondo Beach", "San Pedro", "Long Beach", "Huntington Beach", "Newport Beach", "Laguna Beach", "Dana Point",
         "San Clemente", "Oceanside", "Carlsbad", "Encinitas", "La Jolla", "San Diego", "Coronado", "Imperial Beach", "Avalon", "Tijuana", "Rosarito",
         "Ensenada", "San Quintín"}
TOWNS = ["Gaviota", "Goleta", "Santa Barbara", "Montecito", "Summerland", "Carpinteria", "Ventura", "Oxnard", "Port Hueneme",
         "Malibu", "Pacific Palisades", "Santa Monica", "Venice", "Playa del Rey", "El Segundo", "Manhattan Beach", "Hermosa Beach", "Redondo Beach",
         "San Pedro", "Wilmington", "Long Beach", "Belmont Shore", "Seal Beach", "Huntington Harbour", "Huntington Beach", "Newport Beach", "Balboa",
         "Corona del Mar", "Laguna Beach", "South Laguna", "Dana Point", "Capistrano Beach", "San Clemente", "Oceanside", "Carlsbad", "Leucadia",
         "Encinitas", "Cardiff-by-the-Sea", "Solana Beach", "Del Mar", "La Jolla", "Bird Rock", "Pacific Beach", "Ocean Beach", "San Diego", "Coronado",
         "National City", "Chula Vista", "Imperial Beach", "Tijuana", "Avalon", "Two Harbors"]
MEXICO = [("Playas de Tijuana", 32.528, -117.121), ("Rosarito", 32.360, -117.060), ("Puerto Nuevo", 32.248, -116.944), ("La Misión", 32.093, -116.866),
          ("Ensenada", 31.862, -116.620), ("La Bufadora", 31.723, -116.719), ("Eréndira", 31.280, -116.410), ("Camalú", 30.846, -116.064),
          ("San Quintín", 30.560, -115.938)]
PIERS = [("Goleta Pier", 34.4160, -119.8289), ("Stearns Wharf", 34.4085, -119.6856), ("Ventura Pier", 34.2740, -119.2905),
         ("Port Hueneme Pier", 34.1410, -119.1958), ("Malibu Pier", 34.0353, -118.6779), ("Santa Monica Pier", 34.0092, -118.4973), ("Venice Pier", 33.9776, -118.4685),
         ("Manhattan Beach Pier", 33.8842, -118.4125), ("Hermosa Beach Pier", 33.8616, -118.4013), ("Redondo Beach Pier", 33.8411, -118.3920),
         ("Cabrillo Pier", 33.7085, -118.2780), ("Belmont Pier", 33.7567, -118.1478), ("Seal Beach Pier", 33.7357, -118.1066),
         ("Huntington Beach Pier", 33.6553, -118.0049), ("Newport Pier", 33.6066, -117.9302), ("Balboa Pier", 33.5996, -117.9006),
         ("San Clemente Pier", 33.4196, -117.6209), ("Oceanside Pier", 33.1935, -117.3870), ("Scripps Pier", 32.8665, -117.2546),
         ("Crystal Pier", 32.7966, -117.2578), ("Ocean Beach Pier", 32.7497, -117.2555), ("Shelter Island Pier", 32.7130, -117.2305),
         ("Imperial Beach Pier", 32.5790, -117.1340), ("Green Pleasure Pier", 33.3448, -118.3253)]


def query(layer, where, fields):
    out, off = [], 0
    while True:
        p = {"where": where, "geometry": BOX, "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326, "outFields": fields,
             "returnGeometry": "true", "resultOffset": off, "resultRecordCount": 1000, "f": "json"}
        with urllib.request.urlopen(f"{ENC}/{layer}/query?" + urllib.parse.urlencode(p), timeout=120) as r: d = json.load(r)
        if "error" in d: raise RuntimeError(f"{layer}: {d['error']}")
        out += d.get("features", [])
        if not d.get("exceededTransferLimit"): return out
        off += len(d.get("features", []))


def m(a, b):   # meters between (lat, lon) points
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * k)


def main():
    towns = {}
    for layer in ("enc_approach/MapServer/147", "enc_approach/MapServer/23", "enc_coastal/MapServer/109", "enc_coastal/MapServer/20"):
        for f in query(layer, "OBJNAM IS NOT NULL", "OBJNAM"):
            n, g = f["attributes"]["OBJNAM"], f["geometry"]
            if n in towns: continue
            if "x" in g: towns[n] = (g["y"], g["x"])
            else: pts = [p for ring in g["rings"] for p in ring]; towns[n] = (sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts))
    missing = [n for n in TOWNS if n not in towns]
    if missing: print("not in the charts:", missing)
    rows = [[n, round(towns[n][0], 4), round(towns[n][1], 4), 1 if n in RANK1 else 2] for n in TOWNS if n in towns]
    rows += [[n, la, lo, 1 if n in RANK1 else 2] for n, la, lo in MEXICO]
    lines = query("enc_approach/MapServer/89", "CATSLC IN ('pier','promenade pier')", "OBJNAM")
    segs = [((f["attributes"].get("OBJNAM") or "").strip().lower(), [(p[1], p[0]) for p in path]) for f in lines for path in f["geometry"]["paths"]]
    piers, moved = [], {}
    for n, la, lo in PIERS:
        best = None
        # a charted pier carrying this name wins (Stearns Wharf: Santa Barbara Harbor's longer docks are within 500 m of it);
        # otherwise the longest charted pier within 500 m
        named = [s for nm, s in segs if nm == n.lower() and min(m((la, lo), p) for p in s) <= 1500]
        for s in named or [s for _, s in segs]:
            d = min(m((la, lo), p) for p in s)
            if d > (1500 if named else 500): continue
            length = sum(m(s[i], s[i + 1]) for i in range(len(s) - 1))
            if best is None or length > best[0]: best = (length, s)
        if best and (named or best[0] >= 80):
            s = best[1]; half, acc, mid = best[0] / 2, 0, s[0]
            for i in range(len(s) - 1):
                step = m(s[i], s[i + 1])
                if acc + step >= half: t = (half - acc) / step if step else 0; mid = (s[i][0] + t * (s[i + 1][0] - s[i][0]), s[i][1] + t * (s[i + 1][1] - s[i][1])); break
                acc += step
            moved[n] = round(m((la, lo), mid)); piers.append([n, round(mid[0], 5), round(mid[1], 5), 1])
        else:
            moved[n] = None; piers.append([n, la, lo, 0])   # 0: not checked against a charted pier
    print("piers moved onto the charted pier (m):", moved)
    json.dump({"v": 1, "built": dt.date.today().isoformat(), "source": "Towns: NOAA nautical charts (ENC Direct); Mexico and pier names: SCB · SoCal Bight",
               "towns": rows, "piers": piers}, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"{OUT}: {len(rows)} towns, {len(piers)} piers")


if __name__ == "__main__":
    main()
