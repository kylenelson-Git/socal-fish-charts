"""Tropical storms and hurricanes in the eastern Pacific, from the National Hurricane Center (web/data/storms.json).

Baja and Cabo get hurricanes from June into November; when one is active the app shows where it is, how strong, which way it's
heading, its forecast track and the cone of uncertainty, and a warning at the top of the screen when it's within reach of the
map. NHC's own feed of active storms (CurrentStorms.json) gives each storm's position and strength; its forecast track and cone
come from the advisory's KMZ files (Google Earth files: a zipped KML), read here. Eastern and central Pacific storms only (the
Atlantic's can't reach these waters).

Only a complete list retires a storm. A partial check adds usable reports and carries the other storms with their
original position times, even across multiple missed checks. Only a complete check advances "built".

    python3 storms.py                 # writes ../web/data/storms.json (an empty list when nothing's active)
    python3 storms.py FEED.json       # a saved or made-up feed instead of NHC's (testing)
"""
import datetime as dt, io, json, os, re, sys, time, urllib.request, zipfile
from urllib.error import HTTPError
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import xml.etree.ElementTree as ET
from check import storm_position, storm_time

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


def read_storm(s, sid):
    lat = coordinate(s, "latitude", 60, "NS")
    lon = coordinate(s, "longitude", 180, "EW")
    cls = s.get("classification") if isinstance(s.get("classification"), str) else ""

    def number(key):
        text = str(s.get(key) or "")
        if key == "movementDir": text = text.lstrip("-")
        try: return int(s[key]) if text.isdigit() else None
        except ValueError: return None

    def link(key, field):
        obj = s.get(key)
        return obj.get(field) if isinstance(obj, dict) else None

    st = {"id": sid, "name": s.get("name") or "", "cls": cls, "kind": NAMES.get(cls, "Tropical cyclone"),
          "lat": round(lat, 2), "lon": round(lon, 2), "kt": number("intensity"), "mb": number("pressure"),
          "dir": number("movementDir"), "mph": number("movementSpeed"), "updated": s.get("lastUpdate") or "",
          "link": link("publicAdvisory", "url") or "https://www.nhc.noaa.gov/"}
    for key, fn, name in (("forecastTrack", track, "track"), ("trackCone", cone, "cone")):
        u = link(key, "kmzFile")
        if not u: continue
        try:
            if u.startswith("http"):
                raw = get(u)
            else:
                folder = os.path.dirname(os.path.abspath(sys.argv[1])) if len(sys.argv) > 1 else "."
                with open(u if os.path.isabs(u) else os.path.join(folder, os.path.basename(u)), "rb") as f:
                    raw = f.read()
            st[name] = fn(raw)
        except Exception as e: print(f"storms: {sid} {name}: {str(e)[:120]}")  # noqa: BLE001
    return st


def history_time(d, now):
    """Check that this is a usable history, without applying the publishing age limit."""
    if not isinstance(d, dict) or d.get("v") != 1 or not isinstance(d.get("storms"), list): return None
    stamp = storm_time(d.get("checked") if d.get("partial") is True else d.get("built"))
    if not stamp or stamp > now: return None
    if d["storms"] and not any(storm_position(s) and isinstance(s.get("id"), str)
                               and s["id"].strip().lower().startswith(("ep", "cp")) for s in d["storms"]):
        return None
    return stamp


def previous_file(now):
    """A missing deployment is different from a deployment whose history we couldn't read."""
    local = None
    try:
        with open(OUT) as f: local = json.load(f)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as e:
        print(f"storms: local history unreadable ({str(e)[:120]})")
    local_time = history_time(local, now)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return local if local_time else {}
    owner, name = repo.split("/", 1)
    try:
        d = json.loads(get(f"https://{owner.lower()}.github.io/{name}/data/storms.json", 30, 1))
        remote_time = history_time(d, now)
        if not remote_time: raise ValueError("invalid previous storms.json")
        return local if local_time and local_time > remote_time else d
    except Exception as e:  # noqa: BLE001  (including a response cut short while reading)
        if isinstance(e, HTTPError) and e.code == 404: return local if local_time else {}
        if local_time:
            print(f"::warning::storms: history lookup failed ({str(e)[:120]}), using local storms.json")
            return local
        # The publish gate otherwise treats a missing optional file as safe to omit.
        print(f"::warning::storms: previous history unavailable ({str(e)[:120]}). "
              "Replacement blocked; restore the previous storms.json or retry the storm check.")
        with open(f"{OUT}.blocked", "w") as f: f.write("storm history unavailable\n")
        raise SystemExit(1) from e


def merge_storms(current, previous, now, partial):
    """Completeness decides membership. Report times decide which position wins."""
    def known(*times):
        for stamp in times:
            t = storm_time(stamp)
            if t and t <= now: return stamp
        return None

    built = known(previous.get("built"))
    merged = {}
    for old in previous.get("storms", []):
        if not storm_position(old) or not isinstance(old.get("id"), str): continue
        sid = old["id"].strip().lower()
        if not sid.startswith(("ep", "cp")) or (not partial and sid not in current): continue
        stamp = known(old.get("asOf"), old.get("updated"), built, previous.get("checked"))
        if not stamp: continue
        row = dict(old, id=sid, asOf=stamp)
        if "track" in row:
            row["track"] = [q for q in row["track"] if storm_position(q)] if isinstance(row["track"], list) else []
        merged[sid] = row
    for sid, row in current.items():
        old = merged.get(sid)
        report = known(row["updated"])
        if old:
            if report and storm_time(report) < storm_time(old["asOf"]): continue
            if not report and (row["lat"], row["lon"]) == (old["lat"], old["lon"]): continue
        merged[sid] = dict(row, asOf=report or utc_stamp(now)) if partial else row
    return built, list(merged.values()) if partial else [merged[sid] for sid in current]


def utc_stamp(t):
    return t.isoformat(timespec="seconds" if t.second else "minutes").replace("+00:00", "Z")


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    current, issues = {}, []
    try:
        if len(sys.argv) > 1:
            with open(sys.argv[1]) as f: feed = json.load(f)
        else:
            feed = json.loads(get(FEED))
        active = feed.get("activeStorms")
        if not isinstance(active, list): raise ValueError("missing or invalid activeStorms list")
        if feed.get("partial") is True or feed.get("complete") is False: issues.append("list marked incomplete")
    except Exception as e:  # noqa: BLE001
        active = []
        issues.append(str(e))
    for s in active:
        try:
            sid = (s.get("id") or "").strip().lower()
            if not re.match(r"[a-z]{2}", sid): raise ValueError("missing or invalid storm basin")
            if not sid.startswith(("ep", "cp")): continue
            st = read_storm(s, sid)
            if any(not storm_position(q) for q in st.get("track", [])):
                issues.append(f"{sid}: invalid track point")
                st["track"] = [q for q in st["track"] if storm_position(q)]
            if sid in current:
                issues.append(f"{sid}: duplicate storm")
                prior = storm_time(current[sid]["updated"])
                report = storm_time(st["updated"])
                if prior and (not report or report < prior): continue
            current[sid] = st
            print(f"storms: {st['kind']} {st['name']} at {st['lat']}, {st['lon']}, {st['kt']} kt, track {len(st.get('track', []))} points, cone {len(st.get('cone', []))} points")
        except (AttributeError, TypeError, ValueError, OverflowError) as e:
            issues.append(str(e))
    # A confirmed empty list has no same-ID reports to compare and retires all previous storms.
    previous = previous_file(now) if current or issues else {}
    built, rows = merge_storms(current, previous, now, bool(issues))
    result = {"v": 1, "built": utc_stamp(now), "src": "NOAA National Hurricane Center",
              "storms": rows}
    if issues:
        result.update(partial=True, checked=utc_stamp(now), built=built)
        print(f"::warning::storms: partial check ({issues[0][:160]}), {len(rows)} known, last full check {built or 'unknown'}")
    with open(OUT, "w") as f:
        json.dump(result, f, separators=(",", ":"))
    try: os.remove(f"{OUT}.blocked")
    except FileNotFoundError: pass
    print(f"storms.json: {len(result['storms'])} storms in the eastern and central Pacific")


if __name__ == "__main__":
    main()
