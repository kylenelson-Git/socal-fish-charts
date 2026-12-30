#!/usr/bin/env python3
"""Pipes on the map (spec: "Pipes on the map", Kyle's requests of Dec 11, 2026; v0.25.0, v0.26.0).
pipeline/static_layers.py: NOAA's charted pipes into data/pipes.json: one line per pipe though overlapping charts repeat it
(whole and in pieces too, v0.26.0), its type (sewer, intake, oil or gas, untyped), touching pieces of one pipe measured
together, the depth at its far end, the chart's note, simplification, and the checks. v0.26.0: the outfall table (keep, name,
move, replace, add), the real table's lengths and starts, the shipped file's outfalls measured against their ridges on the
survey tiles, and far-end depths from those tiles. The app: on the Bottom view the pipes always show, labeled from zoom 13 with
the outfall's name; elsewhere (not Wind) only with the wrecks-and-rocks switch; a tap says what it is and how its position
was found; a pipe file that won't load says so and leaves the wrecks.
Usage: python3 tools/test_pipes.py [http://127.0.0.1:8796/]   (the browser part needs the address; the gate passes it)"""
import asyncio, json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); import static_layers as SL

fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name} {info}")

# ---------- 1. NOAA's answer -> data/pipes.json ----------
# NOAA's own records off Dana Point (Dec 11, 2026): each pipe is on two overlapping charts
DANA = json.loads('[{"attributes":{"CATPIP":"4","PRODCT":null,"DSNM":"US4CA1EV.000"},"geometry":{"paths":[[[-117.694669,33.434322],[-117.690334,33.433334],[-117.686559,33.446503],[-117.683796,33.456143],[-117.683661,33.456612],[-117.682404,33.460963],[-117.682347,33.46116],[-117.682215,33.461618],[-117.682197,33.461667]]]}},{"attributes":{"CATPIP":"4","PRODCT":null,"DSNM":"US4CA60M.000"},"geometry":{"paths":[[[-117.694669,33.434322],[-117.690334,33.433334],[-117.686559,33.446503],[-117.683796,33.456143],[-117.683661,33.456612],[-117.682404,33.460963],[-117.682347,33.46116],[-117.682215,33.461618],[-117.682197,33.461667]]]}},{"attributes":{"CATPIP":"4","PRODCT":null,"DSNM":"US4CA60M.000"},"geometry":{"paths":[[[-117.688684,33.461447],[-117.68867,33.458317],[-117.688667,33.457753],[-117.687499,33.45618],[-117.687316,33.455935],[-117.687643,33.455204],[-117.688139,33.454096]]]}},{"attributes":{"CATPIP":"4","PRODCT":null,"DSNM":"US4CA1EV.000"},"geometry":{"paths":[[[-117.688684,33.461447],[-117.68867,33.458317],[-117.688667,33.457753],[-117.687499,33.45618],[-117.687316,33.455935],[-117.687643,33.455204],[-117.688139,33.454096]]]}}]')
def feat(cat, prod, path, inform=None):
    return {"attributes": {"APPROACH.PIPSOL_LINE.CATPIP": cat, "PRODCT": prod, "INFORM": inform, "DSNM": "TEST"}, "geometry": {"paths": [path]}}
EXTRA = [feat("6", "1,2", [[-119.60, 34.30], [-119.55, 34.32], [-119.50, 34.33]]),             # a supply line carrying oil and gas
         feat("3", None, [[-118.40, 33.85], [-118.42, 33.84]]),                                  # an intake
         feat(None, None, [[-118.10, 33.60], [-118.12, 33.62]], "Not  in use.\nAbandoned."),    # untyped, with a chart note
         feat("4", None, [[-117.30, 32.70], [-117.32, 32.69]]),                                  # a sewer pipe in two pieces ...
         feat("4", None, [[-117.32, 32.69], [-117.34, 32.68]]),                                  # ... that touch
         feat("4", None, [[-117.30, 32.70]]),                                                    # one point: not a line
         feat("4", None, [[-110.00, 25.00], [-110.10, 25.10]])]                                  # outside the chart's box
depth = lambda la, lo: (33.4617 - la) * 1200 if la < 33.4617 else 0.0   # meters, deeper to the south; Dana Point's far end: 32.9 m
D = SL.pipes_build(DANA + EXTRA, depth); P = D["pipes"]
check("file: version, date, source, note, counts and pipes", D.get("v") == 1 and {"built", "source", "note", "counts", "pipes"} <= set(D), list(D))
check("each pipe is [type, miles, far-end feet, chart note, [[lat, lon], ...]] (no outfall record without the table)",
      all(len(p) == 5 and isinstance(p[4], list) and len(p[4]) >= 2 and all(len(q) == 2 for q in p[4]) for p in P), P[:1])
check("one line per pipe though two charts repeat it; one-point and out-of-box records dropped", len(P) == 7, [(p[0], p[1]) for p in P])
ends = lambda p: {tuple(p[4][0]), tuple(p[4][-1])}
dana = [p for p in P if ends(p) == {(33.46167, -117.6822), (33.43432, -117.69467)}]
check("the Dana Point pipe: Doheny State Beach to its far end, latitude first", len(dana) == 1, [p[4][:1] + p[4][-1:] for p in P])
dp = dana[0] if dana else ["", 0, None, "", []]
check("the Dana Point pipe is a sewer pipe, 2.3 miles", dp[0] == "sewer" and abs(dp[1] - 2.27) < 0.02, dp[:2])
check("its far end is in about 110 ft (the depth grid, rounded to 10 ft)", dp[2] == 110, dp[2])
check("simplified, but its far end's diffuser leg kept", 2 < len(dp[4]) <= 9 and [33.43333, -117.69033] in dp[4], dp[4])
short = [p for p in P if ends(p) == {(33.46145, -117.68868), (33.4541, -117.68814)}]
check("the short pipe beside it: 0.5 miles", len(short) == 1 and abs(short[0][1] - 0.54) < 0.02 and short[0][0] == "sewer", short)
kinds = {tuple(p[4][0]): p for p in P}
check("oil and gas, intake and untyped lines are typed", kinds.get((34.3, -119.6), [None])[0] == "oil" and kinds.get((33.85, -118.4), [None])[0] == "intake"
      and kinds.get((33.6, -118.1), [None])[0] == "pipe", {k: v[0] for k, v in kinds.items()})
check("the chart's note is kept, spaces tidied", kinds.get((33.6, -118.1), [None] * 4)[3] == "Not in use. Abandoned.", kinds.get((33.6, -118.1)))
pieces = [p for p in P if p[0] == "sewer" and p[4][0][0] < 32.71]
check("two touching pieces of one pipe each give the whole pipe's length (2.7 miles)", len(pieces) == 2 and all(abs(p[1] - 2.70) < 0.03 for p in pieces), pieces)
check("a pipe ashore or in no depth data has no far-end depth", kinds.get((34.3, -119.6), [None] * 3)[2] is None, kinds.get((34.3, -119.6)))
check("counts by type", D["counts"] == {"sewer": 4, "oil": 1, "intake": 1, "pipe": 1}, D["counts"])
probs = SL.pipes_check(D)
check("checks: 7 pipes is far too few", any("7" in x for x in probs), probs)
good = {"pipes": [["sewer", 1.0, 100, "", [[33.0 + k / 1000, -118.0], [33.0 + k / 1000, -118.01]]] for k in range(150)]}
check("checks: 150 good pipes pass", SL.pipes_check(good) == [], SL.pipes_check(good))
bad = {"pipes": good["pipes"][:149] + [["sewer", 1.0, None, "", [[10.0, -100.0], [10.1, -100.1]]]]}
check("checks: a pipe nowhere near the chart is caught", any("outside" in x for x in SL.pipes_check(bad)), SL.pipes_check(bad))
check("checks: an unknown type is caught", any("type" in x for x in SL.pipes_check({"pipes": good["pipes"][:149] + [["cable", 1.0, None, "", [[33.0, -118.0], [33.1, -118.1]]]]})))

# ---------- 2. one count per pipe (v0.26.0): NOAA repeats Point Loma whole and in two halves ----------
WHOLE = feat("4", None, [[-117.24869, 32.68045], [-117.30, 32.6697], [-117.32361, 32.66539]])
HALF1 = feat("4", None, [[-117.24869, 32.68045], [-117.30, 32.6697]]); HALF2 = feat("4", None, [[-117.30, 32.6697], [-117.32361, 32.66539]])
LEGS = feat("4", None, [[-117.32599, 32.67191], [-117.32361, 32.66539], [-117.32505, 32.65852]])   # the diffuser legs: touch, not covered
P2 = SL.pipes_build([HALF1, WHOLE, HALF2, LEGS], depth)["pipes"]
check("a pipe NOAA repeats whole and in halves counts once; its legs, which only touch, stay",
      len(P2) == 2 and sorted(len(p[4]) for p in P2) == [3, 3], [p[4] for p in P2])
check("so Point Loma measures 5.4 miles with its legs, not 9.9", all(abs(p[1] - 5.43) < 0.05 for p in P2), [p[1] for p in P2])

# ---------- 3. the outfall table on test records (v0.26.0) ----------
T = [dict(id="t-replace", act="replace", at=[(33.43432, -117.69467)], c=1, name="Test sewer pipe", owner="Test operator", permit="NPDES CA0000001",
          how="Drawn for the test.", lines=[[(33.46164, -117.68244), (33.43471, -117.69525)]]),
     dict(id="t-keep", act="keep", at=[(32.68, -117.34)], name="Kept pipe", owner="O", permit="NPDES CA0000002", how="Kept."),
     dict(id="t-move", act="move", box=(33.595, -118.125, 33.625, -118.095), n=1, de=-70, dn=5, name="Moved pipe", owner="O", permit="NPDES CA0000003", how="Moved."),
     dict(id="t-add", act="add", name="Added pipe", owner="O", permit="NPDES CA0000004", how="Added.", lines=[[(33.17753, -117.37089), (33.16262, -117.39128)]])]
D3 = SL.pipes_build(DANA + EXTRA, depth, T); P3 = D3["pipes"]
named = {p[5]["n"]: p for p in P3 if len(p) == 6}
check("replace: NOAA's Dana Point line is gone", not [p for p in P3 if ends(p) == {(33.46167, -117.6822), (33.43432, -117.69467)}])
nw = named.get("Test sewer pipe", [None] * 6)
check("replace: the new line is in, with its record (name, operator, permit, how, checked)",
      nw[4] == [[33.46164, -117.68244], [33.43471, -117.69525]] and nw[5] == {"n": "Test sewer pipe", "o": "Test operator", "p": "NPDES CA0000001", "h": "Drawn for the test.", "c": 1}, nw)
check("replace: its own length (2.0 miles) and far-end depth", abs(nw[1] - 2.0) < 0.02 and nw[2] == 110, nw[:3])
check("the short pipe beside it is untouched and unnamed", [len(p) for p in P3 if ends(p) == {(33.46145, -117.68868), (33.4541, -117.68814)}] == [5])
kp = named.get("Kept pipe", [None] * 6)
check("keep: the record rides on NOAA's line, which doesn't move", kp[4] == [[32.69, -117.32], [32.68, -117.34]] and kp[5]["n"] == "Kept pipe", kp)
mv = named.get("Moved pipe", [None] * 6)
dmv = ((mv[4][0][1] + 118.10) * 111320 * math.cos(math.radians(33.6)), (mv[4][0][0] - 33.60) * 110950) if mv[4] else (0, 0)
check("move: 70 m west and 5 m north", mv[4] and abs(dmv[0] + 70) < 2 and abs(dmv[1] - 5) < 2, (mv[4], dmv))
ad = named.get("Added pipe", [None] * 6)
check("add: a pipe NOAA doesn't chart, 1.6 miles", ad[0] == "sewer" and abs(ad[1] - 1.57) < 0.02, ad[:2])
D4 = SL.pipes_build(DANA + EXTRA, depth, T + [dict(id="t-gone", act="keep", at=[(31.0, -116.0)], name="Gone", owner="O", permit="P", how="H.")])
check("a table entry whose chart piece is missing stops the build", any("t-gone" in x for x in SL.pipes_check(D4)), SL.pipes_check(D4))
bad_meta = {"pipes": good["pipes"][:149] + [["sewer", 1.0, None, "", [[33.0, -118.0], [33.1, -118.1]], {"n": "No how", "o": "O", "p": "P"}]]}
check("checks: an outfall record without how its position was found is caught", any("record" in x for x in SL.pipes_check(bad_meta)), SL.pipes_check(bad_meta))

# ---------- 4. the real outfall table ----------
O = {e["id"]: e for e in SL.OUTFALLS}
check("19 outfalls, each named with its operator, its permit and how its position was found",
      len(O) == 19 and all(e["name"] and e["owner"] and e["permit"].startswith("NPDES CA") and e["how"].endswith(".") for e in O.values()), len(O))
check("each action is one of keep, name, move, replace, add, with what it needs",
      all(e["act"] in ("keep", "name", "move", "replace", "add") and (("lines" in e) == (e["act"] in ("replace", "add"))) and (e["act"] == "add" or "at" in e or "box" in e) for e in O.values()))
L = lambda pl: sum(SL._km(pl[i], pl[i + 1]) for i in range(len(pl) - 1)) * 1000 / 0.3048   # feet
dms = lambda d, m, s: d + m / 60 + s / 3600
sjc = O["san-juan-creek"]["lines"][0]
check("San Juan Creek: from its permit's start (33 27 42 N, 117 40 57 W) within 15 m, 10,550 ft long within 1%",
      SL._km(sjc[0], (dms(33, 27, 42), -dms(117, 40, 57))) < 0.015 and abs(L(sjc) / 10550 - 1) < 0.01, (sjc, round(L(sjc))))
gol = O["goleta"]["lines"][0]
check("Goleta: ends within 100 m of the outlet in its permit (34 24 06 N, 119 49 27 W)", SL._km(gol[1], (dms(34, 24, 6), -dms(119, 49, 27))) < 0.1, gol)
check("the three small Santa Barbara Channel pipes say they're unconfirmed, and how far their permits disagree",
      all(O[k]["act"] == "name" and "Not confirmed" in O[k]["how"] and " ft " in O[k]["how"] for k in ("montecito", "summerland", "carpinteria")))
check("San Elijo 8,000 ft and Encina 7,800 ft long, within 1%", abs(L(O["san-elijo"]["lines"][0]) / 8000 - 1) < 0.01 and abs(L(O["encina"]["lines"][0]) / 7800 - 1) < 0.01,
      (round(L(O["san-elijo"]["lines"][0])), round(L(O["encina"]["lines"][0]))))
sb = O["south-bay"]["lines"]; mh1, mh6 = (dms(32, 32, 20.634), -dms(117, 10, 5.508)), (dms(32, 32, 15.546), -dms(117, 10, 59.928))
brg = lambda a, b: math.degrees(math.atan2((b[1] - a[1]) * math.cos(math.radians(a[0])), b[0] - a[0])) % 360
check("South Bay: the seabed pipe from manhole 1 to just past manhole 6, then two diffuser legs of 1,981 ft at 340 and 185 degrees",
      SL._km(sb[0][0], mh1) < 0.01 and 0.005 < SL._km(sb[0][1], mh6) < 0.03 and all(abs(L(l) / 1981 - 1) < 0.01 for l in sb[1:])
      and abs(brg(*sb[1]) - 340) < 1 and abs(brg(*sb[2]) - 185) < 1, [(round(L(l)), round(brg(*l))) for l in sb])

# ---------- 5. the shipped file against the survey: each checked outfall sits on its ridge ----------
def ridge(a, b, half=100.0):
    """The ridge under segment a-b on the survey tiles, averaged along the segment: (offset in m of the strongest ridge
    across it within half m, its height above both sides 14 m away, in m)."""
    import numpy as np
    from scipy import ndimage as ndi
    gpx = 156543.03392 / 2 ** 15 * math.cos(math.radians(a[0]))   # meters per zoom-15 pixel here
    (xa, ya), (xb, yb) = SL.survey_px(*a), SL.survey_px(*b); pad = (half + 90) / gpx
    x0, x1, y0, y1 = int(min(xa, xb) - pad), int(max(xa, xb) + pad) + 1, int(min(ya, yb) - pad), int(max(ya, yb) + pad) + 1
    E = np.full((y1 - y0, x1 - x0), np.nan)
    for ty in range(y0 // 256, (y1 - 1) // 256 + 1):
        for tx in range(x0 // 256, (x1 - 1) // 256 + 1):
            t = SL.survey_tile(tx, ty)
            if t is None: continue
            gy0, gx0 = max(y0, ty * 256), max(x0, tx * 256); gy1, gx1 = min(y1, ty * 256 + 256), min(x1, tx * 256 + 256)
            E[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0] = t[gy0 - ty * 256:gy1 - ty * 256, gx0 - tx * 256:gx1 - tx * 256]
    m = np.isfinite(E); s = 25 / gpx
    with np.errstate(invalid="ignore", divide="ignore"): A = E - ndi.gaussian_filter(np.where(m, E, 0), s) / ndi.gaussian_filter(m * 1.0, s)
    A[~m] = np.nan; F = np.where(m, A, 0.0); M = m * 1.0
    n = max(20, int(math.hypot(xb - xa, yb - ya) * gpx / 8)); t = np.linspace(0, 1, n)
    ux, uy = (xb - xa), (yb - ya); ln = math.hypot(ux, uy); nx, ny = -uy / ln, ux / ln
    def at(c):
        X = xa + ux * t + nx * c / gpx - x0; Y = ya + uy * t + ny * c / gpx - y0
        v = ndi.map_coordinates(F, [Y, X], order=1); ok = ndi.map_coordinates(M, [Y, X], order=1) > .99
        return np.where(ok, v, np.nan)
    best = (None, -9.0)
    for c in np.arange(-half, half + .1, 2.0):
        con = at(c) - .5 * (at(c + 14) + at(c - 14))
        if np.isfinite(con).sum() > n * .3 and np.nanmean(con) > best[1]: best = (float(c), float(np.nanmean(con)))
    return best
def longest(pl): return max(((pl[i], pl[i + 1]) for i in range(len(pl) - 1)), key=lambda s: SL._km(*s))
F = json.load(open(ROOT / "web" / "data" / "pipes.json")); FP = F["pipes"]
by = {}
for p in FP:
    if len(p) == 6 and p[5].get("c"): by.setdefault(p[5]["n"], []).append(p)
check("the shipped file carries the 14 survey-checked outfalls", len(by) == 14, sorted(by))
no_tiles = []
for nm, ps in sorted(by.items()):
    rs = [ridge(*longest(p[4])) for p in ps]
    if all(r[0] is None for r in rs) and all(min(q[0] for q in p[4]) > 34.15 for p in ps): no_tiles.append(nm); continue
    off, h = max(rs, key=lambda r: r[1])
    check(f"{nm}: on its ridge (it peaks {off:+.0f} m from the line, {h:.2f} m high)", off is not None and abs(off) <= 30 and h >= 0.2)
check("north of the app's survey tiles (34.15 N), checked on the same 1 m survey when built: Goleta and Santa Barbara",
      no_tiles == ["Goleta sewer pipe", "Santa Barbara sewer pipe"], no_tiles)
noaa_dana = [[33.43333, -117.69033], [33.46167, -117.6822]]
off, h = ridge(*noaa_dana)
check(f"and the check can tell: NOAA's old Dana Point line is off it (peak {off:+.0f} m away, {h:.2f} m high)", off is None or abs(off) > 30 or h < 0.2)
dana_f = [p for p in FP if len(p) == 6 and p[5]["n"] == "San Juan Creek sewer pipe"]
check("the shipped Dana Point pipe: 2.0 miles, its far end in about 100 ft", len(dana_f) == 1 and abs(dana_f[0][1] - 2.0) < 0.02 and dana_f[0][2] == 100, dana_f[:1])
loma_f = [p for p in FP if len(p) == 6 and p[5]["n"] == "Point Loma sewer pipe"]
check("Point Loma counts once in the shipped file: 5 to 6 miles with its legs (8.97 in v0.25.0)", loma_f and all(p[1] < 6 for p in loma_f) and max(p[1] for p in loma_f) > 5, [p[1] for p in loma_f])
oc_f = [p for p in FP if len(p) == 6 and p[5]["n"] == "Orange County sewer pipe"]
check("Orange County counts once: about 5 miles (10.12 in v0.25.0)", len(oc_f) == 1 and 4.5 < oc_f[0][1] < 5.5, [p[1] for p in oc_f])
check("the shipped file passes its own checks", SL.pipes_check(F) == [], SL.pipes_check(F)[:3])
check("no pipe repeats another in the shipped file", len(SL.drop_covered([{"kind": p[0], "pts": [tuple(q) for q in p[4]], "km": sum(SL._km(p[4][i], p[4][i + 1]) for i in range(len(p[4]) - 1))} for p in FP])) == len(FP))

# ---------- 6. far-end depths from the survey tiles ----------
sd = SL.survey_depth(33.43471, -117.69525)
check("the survey tiles: Dana Point's outlet is about 30 m (100 ft) down", sd is not None and 28 <= sd <= 32, sd)
check("no survey tile (Mexico): no depth from them", SL.survey_depth(31.0, -116.8) is None)

# ---------- 7. the app ----------
BASE = sys.argv[1] if len(sys.argv) > 1 else ""
async def browser():
    from playwright.async_api import async_playwright
    import patient   # waits count the page's own time
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(block=False):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if block:
                # The Bottom layer can ask at startup, before the page signals ready.
                async def missing_pipes(r):
                    await patient.hear(pg)
                    await r.fulfill(status=404, body='')
                await pg.route("**/data/pipes.json*", missing_pipes)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
            return pg
        async def go(pg, mode, lat, lon, z):
            await pg.evaluate("m => { const b = m === 'temps' ? document.querySelector('#btnTemps') : document.querySelector(`#modes [data-mode=${m}]`); if (b.getAttribute('aria-pressed') !== 'true' && !b.classList.contains('on')) b.click(); }", mode); await pg.wait_for_timeout(300)
            await pg.evaluate("([la, lo, z]) => { sfcT.map.setView([la, lo], z, { animate: false }); }", [lat, lon, z]); await pg.wait_for_timeout(900)
        labels = lambda pg: pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip')].map(t => t.textContent)")
        pg = await page()
        shown = lambda pg: pg.evaluate("sfcT.pipesShown()")
        await go(pg, "sat", 33.447, -117.689, 14)
        check("Satellite view, wrecks-and-rocks switch off: no pipes", not await shown(pg) and await pg.evaluate("sfcT.pipeDrawn.length") == 0)
        await go(pg, "gray", 33.447, -117.689, 14)
        drawn = await pg.evaluate("sfcT.pipeDrawn")
        check("Bottom view with the switch off: the pipes show anyway (Kyle, Dec 11)", await shown(pg) and not await pg.evaluate("sfcT.S.struct"), drawn)
        check("Dana Point: the 2.0-mile San Juan Creek sewer pipe is drawn", any(d["n"] == "San Juan Creek sewer pipe" and abs(d["mi"] - 2.0) < 0.03 for d in drawn), drawn)
        check("zoom 14: the line wears its name", "San Juan Creek sewer pipe" in await labels(pg), await labels(pg))
        await go(pg, "gray", 33.4495, -117.6885, 14)
        check("Kyle's view off Dana Point: the outfall's name wins the spot over the short harbor pipe beside it", "San Juan Creek sewer pipe" in await labels(pg), await labels(pg))
        check("the switch's words name the pipes", "pipes" in await pg.evaluate("document.querySelector('#lStruct').parentElement.textContent"))
        await pg.evaluate("(() => { const c = document.querySelector('#lStruct'); if (!c.checked) c.click(); })()"); await pg.wait_for_timeout(1200)
        for mode in ("chart", "sat", "temps"):
            await go(pg, mode, 33.447, -117.689, 14)
            check(f"{mode} view with the switch on: the pipes show", await shown(pg))
        await go(pg, "wind", 33.447, -117.689, 14)
        check("Wind view: hidden, like the wrecks", not await shown(pg) and not await pg.evaluate("sfcT.structShown()"))
        await go(pg, "chart", 33.447, -117.689, 12)
        check("zoom 12: lines without the words", await shown(pg) and "San Juan Creek sewer pipe" not in await labels(pg), await labels(pg))
        await go(pg, "gray", 33.4509, -117.6876, 15)
        xy = await pg.evaluate("(() => { const p = sfcT.map.latLngToContainerPoint([33.45087, -117.68756]), r = sfcT.map.getContainer().getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; })()")
        await pg.mouse.click(xy[0] + 3, xy[1] + 2); await pg.wait_for_timeout(500)
        t = await pg.evaluate("(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; })()")
        check("a tap 3 pixels off the line names the outfall and its operator, its length and depth, how its position was found",
              all(w in t for w in ("San Juan Creek sewer pipe", "South Orange County Wastewater Authority", "about 2 miles long", "100 ft", "seafloor survey", "Not for navigation")), t)
        await go(pg, "chart", 33.447, -117.689, 14)
        await pg.evaluate("document.querySelector('#lStruct').click()"); await pg.wait_for_timeout(500)
        check("switch off on the chart view: the lines go", not await shown(pg) and not await pg.evaluate("sfcT.structShown()"))
        await go(pg, "gray", 33.447, -117.689, 14)
        check("back on the Bottom view: they're there, switch still off", await shown(pg) and not await pg.evaluate("sfcT.S.struct"))
        await go(pg, "gray", 32.6625, -117.3, 13)
        nb = await pg.evaluate("sfcT.pipeDrawn.map(d => d.n)")
        check("Point Loma: named, and drawn once (no repeated pieces)", "Point Loma sewer pipe" in nb and len(nb) == len(set(range(len(nb)))) and await pg.evaluate("new Set(sfcT.pipeDrawn.map(d => d.i)).size === sfcT.pipeDrawn.length"), nb)
        check("no script errors", pg.errs == [], pg.errs)
        pg2 = await page(block=True)
        await go(pg2, "gray", 33.447, -117.689, 14)
        # Count only a notice that stayed visible long enough to read, even if it has since expired.
        t2 = await patient.heard(pg2, "pipe", own=20000)
        check("a pipe file that won't load, on the Bottom view: no lines and a notice", await pg2.evaluate("sfcT.pipeDrawn.length") == 0 and "pipe" in t2, t2)
        await pg2.evaluate("document.querySelector('#lStruct').click()"); await pg2.wait_for_timeout(1500)
        check("and the wrecks and rocks still load", await pg2.evaluate("!!(sfcT.STRUCT && sfcT.STRUCT.items.length)"))
        check("no script errors without the pipe file", pg2.errs == [], pg2.errs)
        await b.close()
if BASE: asyncio.run(browser())
else: print("SKIP the browser part (no address given)")

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
