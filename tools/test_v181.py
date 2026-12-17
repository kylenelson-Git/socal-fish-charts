"""v0.18.1: the hand-built layers reach Point Conception, and Aqua MODIS joins the water color
- reserves: every MPA from Point Dume to San Miguel and Point Conception is in mpa.json, the no-take ones marked no-take, and
  the two special closures say what they limit (boats, not catch); the crosshair readout warns inside them in the app
- fishing blocks, charted structure, bottom samples, town and pier names and the state's rock map cover the new water;
  Stearns Wharf sits on the wharf, not on Santa Barbara Harbor's docks
- kelp.py reads UTM zone 10 (San Miguel, Point Conception) as well as 11, and keeps the new harbors out
- the daily accuracy check (tools/audit_live.py, .github/workflows/accuracy.yml) is wired up

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v181.py http://127.0.0.1:8796/
"""
import asyncio, json, math, pathlib, sys
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; W = ROOT / "web" / "data"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)

# ---------- the files ----------
M = json.load(open(W / "mpa.json")); names = {a["name"]: a for a in M["areas"]}
NORTH = ["Point Conception SMR", "Vandenberg SMR", "Kashtayit SMCA", "Naples SMCA", "Campus Point SMCA (No-Take)", "Goleta Slough SMCA (No-Take)",
         "Point Dume SMR", "Point Dume SMCA", "Anacapa Island SMR", "Anacapa Island SMCA", "Scorpion SMR", "Painted Cave SMCA", "Gull Island SMR",
         "Skunk Point SMR", "Carrington Point SMR", "Harris Point SMR", "Richardson Rock SMR", "Judith Rock SMR", "Footprint SMR"]
check("reserves_reach_point_conception", len(M["areas"]) >= 60 and all(n in names for n in NORTH), sorted(set(NORTH) - set(names)))
check("no_take_marked", all(a["noTake"] for a in M["areas"] if a["type"] in ("SMR", "FMR") or "No-Take" in a["type"])
      and not any(a["noTake"] for a in M["areas"] if a["type"] in ("SMCA", "FMCA")), [a["name"] for a in M["areas"] if a["type"] in ("SMR", "FMR") and not a["noTake"]])
sc = {n: a["rule"] for n, a in names.items() if "Special Closure" in a["type"]}
check("special_closures_say_boats", sc.get("San Miguel Island Special Closure", "").startswith("special closure: boats must stay at least 300 yards")
      and "120 ft" in sc.get("Anacapa Island Special Closure", "") and "Jan 1–Oct 31" in sc.get("Anacapa Island Special Closure", "")
      and all("CDFW" in r for r in sc.values()) and not any("limited take" in r for r in sc.values()), sc)
B = json.load(open(W / "blocks.json"))["blocks"]
bc = [(np.mean([p[0] for r in b["rings"] for p in r]), np.mean([p[1] for r in b["rings"] for p in r])) for b in B]
check("blocks_reach_the_channel", len(B) >= 200 and any(la > 34.2 and lo < -120.0 for la, lo in bc) and any(la > 34.0 and -119.6 < lo < -119.2 for la, lo in bc), len(B))
P = json.load(open(W / "places.json")); towns = {t[0]: t for t in P["towns"]}; piers = {p[0]: p for p in P["piers"]}
m_ = lambda a, b: math.hypot((a[0] - b[0]) * 111320, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
check("towns_up_the_coast", all(t in towns for t in ("Santa Barbara", "Ventura", "Oxnard", "Goleta", "Carpinteria", "Port Hueneme"))
      and all(towns[t][3] == 1 for t in ("Santa Barbara", "Ventura", "Oxnard")), [t for t in towns if towns[t][1] > 34.1])
check("stearns_wharf_on_the_wharf", "Stearns Wharf" in piers and m_(piers["Stearns Wharf"][1:3], (34.4106, -119.6858)) < 150, piers.get("Stearns Wharf"))
check("north_piers", all(p in piers for p in ("Goleta Pier", "Ventura Pier", "Port Hueneme Pier")) and m_(piers["Goleta Pier"][1:3], (34.4157, -119.8290)) < 300
      and m_(piers["Ventura Pier"][1:3], (34.2745, -119.2905)) < 300, {p: piers.get(p) for p in ("Goleta Pier", "Ventura Pier", "Port Hueneme Pier")})
S = json.load(open(W / "structure.json"))["items"]
check("structure_up_north", sum(1 for x in S if x[1] > 34.0 or x[2] < -120.0) >= 300, sum(1 for x in S if x[1] > 34.0 or x[2] < -120.0))
BO = json.load(open(W / "bottom.json"))
check("bottom_samples_up_north", sum(1 for p in BO["pts"] if p[0] > 34.0 or p[1] < -120.0) >= 300, sum(1 for p in BO["pts"] if p[0] > 34.0 or p[1] < -120.0))
R = json.load(open(W / "rock.json")); cv = R["cov"]
z14 = [t for t in R["t"]["14"]]; n = 2 ** 14
north14 = [t for t in z14 if math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (t[1] + .5) / n)))) > 34.15]
west14 = [t for t in z14 if (t[0] + .5) / n * 360 - 180 < -120.0]
check("rock_map_up_north", cv["lat0"] + cv["ny"] * cv["res"] >= 34.59 and cv["lon0"] <= -120.74 and len(north14) >= 150 and len(west14) >= 20, (cv["lat0"], cv["lon0"], cv["nx"], cv["ny"], len(north14), len(west14)))
check("rock_harbors_up_north", [34.398, -119.700, 34.412, -119.684] in R["harbors"] and len(R["harbors"]) >= 16, len(R["harbors"]))

# ---------- kelp: zone 10 as well as 11 ----------
sys.path.insert(0, str(ROOT / "pipeline")); import kelp
E, N = kelp.ll2utm(np.array(34.04), np.array(-120.37), 10); la, lo = kelp.utm2ll(float(E), float(N), 10)
check("kelp_zone10_math", abs(la - 34.04) < 1e-5 and abs(lo + 120.37) < 1e-5 and 740000 < float(E) < 745000, (float(E), float(N), la, lo))
fake = {"features": [{"properties": {"mgrs:utm_zone": z, "mgrs:latitude_band": "S", "mgrs:grid_square": sq, "eo:cloud_cover": 3.0,
                                     "datetime": "2026-12-01T18:40:00Z"}} for z, sq in ((10, "GC"), (11, "KU"), (12, "AA"))], "links": []}
real_http = kelp.http; kelp.http = lambda *a, **k: json.dumps(fake).encode()
try: by = kelp.scenes(30, 8, set())
finally: kelp.http = real_http
check("kelp_reads_zone_10", sorted(by) == ["10SGC", "11SKU"], sorted(by))
check("kelp_box_and_harbors", kelp.BOX[0] <= -120.5 and kelp.BOX[3] >= 34.5 and [34.398, -119.700, 34.412, -119.684] in kelp.HARBORS and kelp.MAX_KM2 >= 200,
      (kelp.BOX, kelp.MAX_KM2))

# ---------- the accuracy check is wired up ----------
wf = (ROOT / ".github/workflows/accuracy.yml").read_text()
check("daily_accuracy_check", "python3 tools/audit_live.py --quick" in wf and "schedule:" in wf and (ROOT / "tools/audit_live.py").exists())
# the scorer loads pipeline/coastdir.py (NumPy) for matched current rows: the score step must install NumPy at daily.yml's pin
# (Dec 16: three scheduled runs saved samples but failed to score on a missing NumPy, hidden by continue-on-error)
import re as _re
_score = wf.split("name: Score what has come due", 1)[-1].split("- name:", 1)[0]
_pin = _re.search(r"numpy==([\d.]+)", (ROOT / ".github/workflows/daily.yml").read_text())
check("accuracy_score_step_installs_numpy_at_daily_pin", bool(_pin) and f"numpy=={_pin.group(1)}" in _score and _score.index("numpy==") < _score.index("accuracy_log.py score"), _score[:300])

# ---------- the app: the crosshair warns inside the new reserves ----------
def inside_point(a):
    las = [p[0] for r in a["rings"] for p in r]; los = [p[1] for r in a["rings"] for p in r]
    def ins(la, lo):
        c = False
        for r in a["rings"]:
            for k in range(len(r)):
                (a1, o1), (a2, o2) = r[k], r[k - 1]
                if (a1 > la) != (a2 > la) and lo < (o2 - o1) * (la - a1) / (a2 - a1) + o1: c = not c
        return c
    best = None
    for i in range(1, 30):
        for j in range(1, 30):
            la, lo = min(las) + (max(las) - min(las)) * i / 30, min(los) + (max(los) - min(los)) * j / 30
            if ins(la, lo):
                d = min(abs(la - x) + abs(lo - y) for x, y in zip(las, los))
                if best is None or d > best[0]: best = (d, la, lo)
    return best[1:]
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
SEED = (f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); "
        "localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }")
VIEW = "([a, b, z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: a, lon: b, z}}))"
TAP = """([la, lo]) => { const m = sfcT.map, p = m.latLngToContainerPoint([la, lo]); m.fire('click', { latlng: L.latLng(la, lo), containerPoint: p, layerPoint: m.containerPointToLayerPoint(p) }); }"""
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx); await ctx.add_init_script(SEED)
        await ctx.route("https://api.weather.gov/alerts/**", lambda r: r.fulfill(status=200, body='{"features": []}', headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"}))
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(2000)
        await pg.evaluate("document.querySelector('#lMpa') && !document.querySelector('#lMpa').checked && document.querySelector('#lMpa').click()")
        await pg.wait_for_timeout(1200)
        for nm in ("Anacapa Island SMR", "Point Conception SMR", "Harris Point SMR", "San Miguel Island Special Closure"):
            la, lo = inside_point(names[nm])
            await pg.evaluate(VIEW, [la, lo, 12]); await pg.wait_for_timeout(900)
            await pg.evaluate(TAP, [la, lo]); await pg.wait_for_timeout(900)
            row = await pg.evaluate("(() => { const r = document.querySelector('#readout .mparow'); return r ? r.textContent : ''; })()")
            want = "🚫" if names[nm]["noTake"] else "⚠️"
            check("readout_inside_" + nm.split(" ")[0].lower() + "_" + nm.split(" ")[1].lower(), f"Inside {nm}" in row and row.startswith(want), (round(la, 4), round(lo, 4), row[:200]))
        await pg.evaluate(VIEW, [34.20, -119.95, 11]); await pg.wait_for_timeout(700); await pg.evaluate(TAP, [34.20, -119.95]); await pg.wait_for_timeout(800)
        row = await pg.evaluate("(() => { const r = document.querySelector('#readout .mparow'); return r ? r.textContent : ''; })()")
        check("open_channel_water_no_warning", row == "", row[:200])
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails or "none")
    sys.exit(1 if fails else 0)
asyncio.run(run())
