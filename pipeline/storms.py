"""Tropical storms and hurricanes in the eastern Pacific, from the National Hurricane Center (web/data/storms.json).

Baja and Cabo get hurricanes from June into November; when one is active the app shows where it is, how strong, which way it's
heading, its forecast track and the cone of uncertainty, and a warning at the top of the screen when it's within reach of the
map. NHC's own feed of active storms (CurrentStorms.json) gives each storm's position and strength; its forecast track and cone
come from the advisory's KMZ files (Google Earth files: a zipped KML), read here. Eastern and central Pacific storms only (the
Atlantic's can't reach these waters).

If NHC can't be reached, the last good file stays (from the live site) for 12 hours: a storm warning must not vanish because of
one failed download, and must not linger long after the advisory it came from.

    python3 storms.py                 # writes ../web/data/storms.json (an empty list when nothing's active)
    python3 storms.py FEED.json       # a saved or made-up feed instead of NHC's (testing)
"""
import datetime as dt, io, json, os, re, sys, time, urllib.request, zipfile
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import xml.etree.ElementTree as ET

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "data", "storms.json")
FEED = "https://www.nhc.noaa.gov/CurrentStorms.json"
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
KML = "{http://www.opengis.net/kml/2.2}"
NAMES = {"HU": "Hurricane", "TS": "Tropical Storm", "TD": "Tropical Depression", "PTC": "Potential Tropical Cyclone", "STS": "Subtropical Storm",
         "STD": "Subtropical Depression", "PC": "Post-Tropical Cyclone", "TY": "Typhoon", "RL": "Remnant Low"}


def get(u, timeout=60, tries=2):
    err = None
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r: return r.read()
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(3)
    raise err


def kml_of(raw):
    """The first .kml in a KMZ (or the bytes themselves if it's plain KML), parsed."""
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(".kml")); raw = z.read(name)
    return ET.fromstring(raw)


def coords(text):
    out = []
    for c in (text or "").split():
        p = c.split(",")
        if len(p) >= 2: out.append([round(float(p[1]), 3), round(float(p[0]), 3)])   # [lat, lon]
    return out


def track(raw):
    """Forecast points: [{lat, lon, t (label as NHC writes it), kt, cls}] from the track KMZ's placemarks."""
    pts = []
    for pm in kml_of(raw).iter(KML + "Placemark"):
        pt = pm.find(f".//{KML}Point/{KML}coordinates")
        if pt is None: continue
        c = coords(pt.text)
        if not c: continue
        data = {(d.get("name") or "").upper(): (d.findtext(f"{KML}value") or d.text or "").strip() for d in pm.iter() if d.tag in (KML + "Data", KML + "SimpleData")}
        txt = " ".join(x.strip() for x in pm.itertext())
        kt = data.get("MAXWIND") or (re.search(r"(?:Max(?:imum)? ?Wind|Intensity)[^0-9]{0,20}(\d{2,3}) ?(?:kt|knots)", txt, re.I) or [None, None])[1]
        when = data.get("FLDATELBL") or data.get("DATELBL") or (re.search(r"Valid at:?\s*([^<\n]+?(?:AM|PM)[^<\n]*)", txt) or [None, ""])[1].strip()
        cls = data.get("TCDVLP") or data.get("STORMTYPE") or ""
        pts.append({"lat": c[0][0], "lon": c[0][1], "t": when[:40], "kt": int(kt) if kt and str(kt).isdigit() else None, "cls": cls[:30]})
    return pts


def cone(raw):
    """The cone of uncertainty: its outer ring as [[lat, lon], ...], thinned to about 120 points."""
    best = []
    for poly in kml_of(raw).iter(KML + "Polygon"):
        ring = poly.find(f".//{KML}outerBoundaryIs//{KML}coordinates")
        c = coords(ring.text if ring is not None else "")
        if len(c) > len(best): best = c
    step = max(1, len(best) // 120)
    return best[::step] + ([best[-1]] if best and (len(best) - 1) % step else [])


def coordinate(storm, key, limit, directions):
    """Use the numeric position if usable, otherwise try the hemisphere label."""
    value = storm.get(key + "Numeric")
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            n = float(value)
            if -limit <= n <= limit: return n
        except (ValueError, OverflowError):
            pass
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([NSEW])\s*", str(storm.get(key) or ""), re.I)
    if m and m[2].upper() in directions:
        n = float(m[1])
        if n <= limit: return -n if m[2].upper() in "SW" else n
    raise ValueError(f"{storm['id']}: missing or invalid {key}")


def main():
    now = dt.datetime.now(dt.timezone.utc)
    try:
        feed = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else json.loads(get(FEED))
        # Only an explicit list can report that there are no active storms.
        active = feed.get("activeStorms")
        if not isinstance(active, list): raise ValueError("missing or invalid activeStorms list")
        out = []
        for s in active:
            sid = (s.get("id") or "").strip().lower()
            if not re.match(r"[a-z]{2}", sid): raise ValueError("missing or invalid storm basin")
            if not sid.startswith(("ep", "cp")): continue
            lat = coordinate(s, "latitude", 90, "NS")
            lon = coordinate(s, "longitude", 180, "EW")
            cls = s.get("classification") or ""
            st = {"id": sid, "name": s.get("name") or "", "cls": cls, "kind": NAMES.get(cls, "Tropical cyclone"), "lat": round(lat, 2), "lon": round(lon, 2),
                  "kt": int(s["intensity"]) if str(s.get("intensity") or "").isdigit() else None, "mb": int(s["pressure"]) if str(s.get("pressure") or "").isdigit() else None,
                  "dir": int(s["movementDir"]) if str(s.get("movementDir") or "").lstrip("-").isdigit() else None,
                  "mph": int(s["movementSpeed"]) if str(s.get("movementSpeed") or "").isdigit() else None,
                  "updated": s.get("lastUpdate") or "", "link": (s.get("publicAdvisory") or {}).get("url") or "https://www.nhc.noaa.gov/"}
            for key, fn, name in (("forecastTrack", track, "track"), ("trackCone", cone, "cone")):
                u = (s.get(key) or {}).get("kmzFile")
                if not u: continue
                try: st[name] = fn(get(u) if u.startswith("http") else open(u if os.path.isabs(u) else os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])) if len(sys.argv) > 1 else ".", os.path.basename(u)), "rb").read())
                except Exception as e: print(f"storms: {sid} {name}: {str(e)[:120]}")  # noqa: BLE001
            out.append(st); print(f"storms: {st['kind']} {st['name']} at {st['lat']}, {st['lon']}, {st['kt']} kt, track {len(st.get('track', []))} points, cone {len(st.get('cone', []))} points")
        with open(OUT, "w") as f:
            json.dump({"v": 1, "built": now.strftime("%Y-%m-%dT%H:%MZ"), "src": "NOAA National Hurricane Center", "storms": out}, f, separators=(",", ":"))
        print(f"storms.json: {len(out)} active in the eastern and central Pacific")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::storms: NHC feed unavailable ({str(e)[:160]})")
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if "/" in repo:
            owner, name = repo.split("/", 1)
            try:
                d = json.loads(get(f"https://{owner.lower()}.github.io/{name}/data/storms.json", 30, 1))
                if (now - dt.datetime.fromisoformat(d["built"].replace("Z", "+00:00"))).total_seconds() < 12 * 3600:
                    with open(OUT, "w") as f:
                        json.dump(d, f, separators=(",", ":"))
                    print("storms: kept the live site's copy")
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    main()
