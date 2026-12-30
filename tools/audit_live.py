"""Independent accuracy check of the app's live data against outside measurements (v0.18.1).

    python3 tools/audit_live.py                      (the live site)
    python3 tools/audit_live.py http://127.0.0.1:8796/
    python3 tools/audit_live.py --quick              (a day's sample of the reserves: what .github/workflows/accuracy.yml runs)

It reads the files the app itself loads, not the pipeline's own scores, and compares them with things measured or published
separately:
 1. Water temperature: the chart at each buoy vs that buoy's latest reading (data/now.json, which a separate script pulls from
    NDBC and CDIP). The chart is tuned to the buoys, so close agreement here says the published map matches them; the
    build's hidden-buoy test (stats.loo, each buoy left out in turn) is the honest out-of-sample number and is shown with it.
 2. Wind and seas: the NWS forecast frame nearest each buoy's reading vs what the buoy measured.
 3. Reserves: points in, around and between the reserves, asked of the app's reserve map (data/mpa.json, even-odd over its
    rings, as the app does) and of CDFW's own reserve service. Disagreements within 60 m of a boundary are expected (the map
    keeps boundaries to about 20 m) and counted separately.
Exit status 1 when a part fails its limit (temps: median gap over 0.5 F or any buoy over 2 F; reserves: any disagreement
away from a boundary). Wind and seas are reported, not graded: a forecast is expected to miss by a few knots and a foot.
"""
import base64, datetime as dt, json, math, random, statistics as st, subprocess, sys, time, urllib.parse

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]; QUICK = "--quick" in sys.argv
BASE = (ARGS[0] if ARGS else "https://kylenelson-git.github.io/socal-fish-charts/").rstrip("/") + "/"
CDFW_MPA = "https://services2.arcgis.com/Uq9r85Potqm3MfRV/arcgis/rest/services/biosds582_fpu/FeatureServer/0/query"
NOW = dt.datetime.now(dt.timezone.utc)
bad = []

def get(url, tries=3):
    for k in range(tries):
        p = subprocess.run(["curl", "-sS", "--fail", "-m", "60", url], capture_output=True)
        if p.returncode == 0: return p.stdout
        time.sleep(2 + 3 * k)
    raise RuntimeError(f"{url[:120]}: {p.stderr.decode()[:200]}")
def when(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))

# ---------- 1. water temperature: the chart vs the buoys' latest readings ----------
app = json.loads(get(BASE + "data/app.json")); now = json.loads(get(BASE + "data/now.json"))
g = app["grid"]; kind, b64 = (app.get("temp15") or app["temp"]).split(":", 1); raw = base64.b64decode(b64)   # the map the app reads: the wide scale when the file has it
assert kind in ("t8", "t15"), kind
F0, STEP = (50, 0.15) if kind == "t15" else (55, 0.1)       # t15: 50 F + 0.15 steps; t8: 55 F + tenths (app.js unpack)
T = [None if v == 255 else F0 + STEP * v for v in raw]
def chart(lat, lon):   # bilinear over the cells that have a value, as the app's sampler does
    x, y = (lon - g["lon0"]) / g["res"], (lat - g["lat0"]) / g["res"]
    if not (0 <= x <= g["nx"] - 1 and 0 <= y <= g["ny"] - 1): return None
    i, j = int(x), int(y); fx, fy = x - i, y - j; s = w = 0.0
    for ii, jj, ww in ((i, j, (1 - fx) * (1 - fy)), (min(i + 1, g["nx"] - 1), j, fx * (1 - fy)), (i, min(j + 1, g["ny"] - 1), (1 - fx) * fy),
                       (min(i + 1, g["nx"] - 1), min(j + 1, g["ny"] - 1), fx * fy)):
        v = T[jj * g["nx"] + ii]
        if v is not None and ww > 0: s += v * ww; w += ww
    return s / w if w > 0 else None
print(f"1. WATER TEMPERATURE  chart built {app['built']}, tuned to buoys through {app['stats']['buoyEnd']}")
gaps = []
for s in now["stations"]:
    if s.get("waterF") is None or not s.get("waterT"): continue
    age_h = (NOW - when(s["waterT"])).total_seconds() / 3600
    c = chart(s["lat"], s["lon"])
    if c is None or age_h > 6: continue
    d = c - s["waterF"]; gaps.append(abs(d))
    print(f"   {s['name'][:34]:34} buoy {s['waterF']:5.1f}  chart {c:5.1f}  gap {d:+.1f} F   ({age_h:.1f} h old)")
if gaps:
    med, mx = st.median(gaps), max(gaps)
    print(f"   -> {len(gaps)} buoys: median gap {med:.2f} F, largest {mx:.2f} F.  Hidden-buoy test (each buoy left out of the tuning): "
          f"typical miss {app['stats']['loo']} F, worst {app['stats']['looMax']} F over {app['stats']['nbuoy']} buoys")
    if med > 0.5 or mx > 2.0: bad.append(f"temps: median gap {med:.2f} F, largest {mx:.2f} F")
else: bad.append("temps: no fresh buoy readings to compare")

# ---------- 2. wind and seas: the NWS forecast vs the buoys ----------
W = json.loads(get(BASE + "data/wind.json"))
VAL = {c: v for v, c in enumerate(c for c in range(35, 127) if c != 92)}
def field(k, f, lat, lon, scale=1.0, angle=False):
    x, y = (lon - W["lon0"]) / W["res"], (lat - W["lat0"]) / W["res"]
    if not (0 <= x <= W["nx"] - 1 and 0 <= y <= W["ny"] - 1): return None
    i, j = int(x), int(y); fx, fy = x - i, y - j; acc = []
    for ii, jj, ww in ((i, j, (1 - fx) * (1 - fy)), (min(i + 1, W["nx"] - 1), j, fx * (1 - fy)), (i, min(j + 1, W["ny"] - 1), (1 - fx) * fy),
                       (min(i + 1, W["nx"] - 1), min(j + 1, W["ny"] - 1), fx * fy)):
        v = VAL.get(ord(W[k][f][jj * W["nx"] + ii]))
        if v is not None and ww > 0: acc.append((v / scale, ww))
    if not acc: return None
    wt = sum(a[1] for a in acc)
    if angle:
        xs = sum(math.cos(math.radians(a * 4)) * w_ for a, w_ in acc); ys = sum(math.sin(math.radians(a * 4)) * w_ for a, w_ in acc)
        return math.degrees(math.atan2(ys, xs)) % 360
    return sum(a * w_ for a, w_ in acc) / wt
frames = [when(t) for t in W["t"]]
print(f"\n2. WIND AND SEAS  NWS forecast built {W['built']} vs buoy readings")
ws, wd, wv = {"buoy": [], "shore": []}, {"buoy": [], "shore": []}, []   # offshore buoys (46xxx) vs shore, pier and harbor stations
for s in now["stations"]:
    for key, k in (("windT", "s"), ("waveT", "w")):
        if not s.get(key): continue
        t = when(s[key]); f = min(range(len(frames)), key=lambda n: abs((frames[n] - t).total_seconds()))
        if abs((frames[f] - t).total_seconds()) > 2 * 3600: continue
        if k == "s" and s.get("windKn") is not None:
            sp = field("s", f, s["lat"], s["lon"]); di = field("d", f, s["lat"], s["lon"], angle=True); kind = "buoy" if s["id"][:1].isdigit() else "shore"
            if sp is None: continue
            ws[kind].append(sp - s["windKn"]); line = f"   {s['name'][:34]:34} wind: buoy {s['windKn']:4.0f} kn"
            if s.get("windDir") is not None and di is not None and s["windKn"] >= 5:
                dd = (di - s["windDir"] + 180) % 360 - 180; wd[kind].append(abs(dd)); line += f" from {s['windDir']:3.0f}°, forecast {sp:4.0f} kn from {di:3.0f}° (off {dd:+.0f}°)"
            else: line += f", forecast {sp:4.0f} kn"
            print(line)
        if k == "w" and s.get("waveFt") is not None:
            fv = field("w", f, s["lat"], s["lon"], scale=2)
            if fv is not None: wv.append(fv - s["waveFt"]); print(f"   {s['name'][:34]:34} seas: buoy {s['waveFt']:4.1f} ft, forecast {fv:4.1f} ft")
for kind, label in (("buoy", "offshore buoys"), ("shore", "shore, pier and harbor stations (sheltered; the forecast grid is 12 km)")):
    if ws[kind]: print(f"   -> wind at {len(ws[kind])} {label}: typical miss {st.median(map(abs, ws[kind])):.1f} kn (forecast "
                       f"{'higher' if st.median(ws[kind]) > 0 else 'lower'} by {abs(st.median(ws[kind])):.1f} kn on the median)"
                       + (f"; direction typically {st.median(wd[kind]):.0f}° off where the wind was 5 kn or more" if wd[kind] else ""))
if wv: print(f"   -> seas: {len(wv)} buoys, typical miss {st.median(map(abs, wv)):.1f} ft (forecast {'higher' if st.median(wv) > 0 else 'lower'} by {abs(st.median(wv)):.1f} ft on the median)")

# ---------- 3. reserves: the app's map vs CDFW's own service ----------
M = json.loads(get(BASE + "data/mpa.json"))["areas"]
def inside(ring, la, lo):
    c = False
    for k in range(len(ring)):
        (a1, o1), (a2, o2) = ring[k], ring[k - 1]
        if (a1 > la) != (a2 > la) and lo < (o2 - o1) * (la - a1) / (a2 - a1) + o1: c = not c
    return c
def app_at(la, lo): return {a["name"] for a in M if sum(inside(r, la, lo) for r in a["rings"]) % 2}
def edge_m(la, lo):   # meters to the nearest boundary in the app's map
    best = 1e9; kx = 111320 * math.cos(math.radians(la))
    for a in M:
        for r in a["rings"]:
            for k in range(len(r)):
                (a1, o1), (a2, o2) = r[k - 1], r[k]
                ax, ay, bx, by = (o1 - lo) * kx, (a1 - la) * 111320, (o2 - lo) * kx, (a2 - la) * 111320
                dx, dy = bx - ax, by - ay; L2 = dx * dx + dy * dy
                t = 0 if L2 == 0 else max(0, min(1, -(ax * dx + ay * dy) / L2)); best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best
def cdfw_at(la, lo):
    q = urllib.parse.urlencode({"geometry": f"{lo},{la}", "geometryType": "esriGeometryPoint", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                                "outFields": "NAME", "returnGeometry": "false", "f": "json"})
    d = json.loads(get(CDFW_MPA + "?" + q))
    if "features" not in d: raise RuntimeError(str(d)[:200])
    return {f["attributes"]["NAME"] for f in d["features"]}
rnd = random.Random(42 if not QUICK else NOW.strftime("%Y%m%d")); pts = []
for a in (M if not QUICK else rnd.sample(M, min(25, len(M)))):   # each reserve (--quick: 25 of them, a different 25 each day): two points inside, one just past its corner
    las = [p[0] for r in a["rings"] for p in r]; los = [p[1] for r in a["rings"] for p in r]
    got = 0
    for _ in range(400):
        la, lo = rnd.uniform(min(las), max(las)), rnd.uniform(min(los), max(los))
        if a["name"] in app_at(la, lo): pts.append((la, lo)); got += 1
        if got == 2: break
    pts.append((max(las) + 0.004, max(los) + 0.004))
print(f"\n3. RESERVES  {len(M)} areas in the app's map; asking CDFW's service about {len(pts)} points")
agree = edge = 0; miss = []
for la, lo in pts:
    A, C = app_at(la, lo), cdfw_at(la, lo); time.sleep(0.15)
    if A == C: agree += 1; continue
    e = edge_m(la, lo)
    if e <= 60: edge += 1
    else: miss.append((round(la, 5), round(lo, 5), sorted(A), sorted(C), round(e)))
print(f"   -> {agree} points agree, {edge} differ within 60 m of a boundary, {len(miss)} differ away from one")
for m_ in miss[:12]: print(f"      {m_[0]}, {m_[1]}: app {m_[2]} vs CDFW {m_[3]} ({m_[4]} m from the app's nearest boundary)")
if miss: bad.append(f"reserves: {len(miss)} points disagree with CDFW away from a boundary")

# ---------- 4. the past-day files (past.yml makes one a day; the radar's server drops a day after about 91): seen from outside, in case that job itself stops ----------
# past.yml was switched off on Dec 24, 2026: its server asked programs not to download there (plans/past-days.md; since then it reads the hourly build's own copies). PAST_OFF is what was on file by then. While nothing
# newer is on the site, old dates are expected; once a newer date shows, the job is running again and the limits below are back by themselves. A loss counts either way.
PAST_OFF = {"sst": "2026-12-22", "cur2": "2026-12-22", "obs": "2026-12-21"}; PAST_HAVE = ("2023-03-11", "2026-12-22")
PAST_DAYS = {"sst": 5, "obs": 6}      # days without a new date before it counts, radar 9: the copies hold temperature for 6 days and the buoys for 9, so this is said while nothing is lost yet
try:
    ix = json.loads(get(BASE + "data/past/index.json")); last = {p: d or "" for p, d in ix["last"].items()}; old = lambda p: (NOW - dt.timedelta(days=PAST_DAYS.get(p, 9))).date().isoformat()
    if ix["v"] != 1: raise ValueError(f"version {ix['v']}, which the app refuses")
    for d in filter(None, last.values()): dt.date.fromisoformat(d)
    print("\n4. PAST DAYS  newest date of each kind:", ", ".join(f"{p} {d or 'none'}" for p, d in last.items()))
    on = any(d > PAST_OFF.get(p, "") for p, d in last.items()); why = "saved dates are missing"
    if not any(a <= PAST_HAVE[0] and b >= PAST_HAVE[1] for a, b in ix["have"]): late = [f"on file {ix['have']}, was {' to '.join(PAST_HAVE)}"[:200]]
    elif on: late = [f"{p} {d or 'none'}" for p, d in last.items() if d < old(p)]; why = "nothing new for days"
    else: late = [f"{p} {last.get(p) or 'none'}, was {d}" for p, d in PAST_OFF.items() if last.get(p, "") < d]
    if not on: print("   -> the daily download is switched off, so these stay as they are")
except Exception as e: late = [f"{type(e).__name__} {e}"[:120]]; why = "the list can't be read"  # noqa: BLE001
if late: bad.append(f"past-day files: {why}: " + ", ".join(late))

print("\nRESULT:", "all parts within their limits" if not bad else "; ".join(bad))
sys.exit(1 if bad else 0)
