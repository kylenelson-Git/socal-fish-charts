#!/usr/bin/env python3
"""Pipes on the map (spec: "Pipes on the map", Kyle's request, approved Dec 11, 2026; v0.25.0).
pipeline/static_layers.py: NOAA's charted pipes into data/pipes.json: one line per pipe though overlapping charts repeat it,
its type (sewer, intake, oil or gas, untyped), touching pieces of one pipe measured together, the depth at its far end, the
chart's note, simplification, and the checks. The app: the lines show under the wrecks-and-rocks switch in every view but Wind,
a "Sewer pipe" label from zoom 13, a tap says what it is, and a pipe file that won't load says so and leaves the wrecks.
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
check("each pipe is [type, miles, far-end feet, chart note, [[lat, lon], ...]]",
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

# ---------- 2. the app ----------
BASE = sys.argv[1] if len(sys.argv) > 1 else ""
async def browser():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(block=False):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if block: await pg.route("**/data/pipes.json*", lambda r: r.fulfill(status=404, body=''))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
            return pg
        async def go(pg, mode, lat, lon, z):
            await pg.click(f"[data-mode={mode}]"); await pg.wait_for_timeout(300)
            await pg.evaluate("([la, lo, z]) => { sfcT.map.setView([la, lo], z, { animate: false }); }", [lat, lon, z]); await pg.wait_for_timeout(900)
        labels = lambda pg: pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip')].map(t => t.textContent)")
        pg = await page()
        await go(pg, "gray", 33.447, -117.689, 14)
        check("off at first: no pipe lines until the switch is on", await pg.evaluate("sfcT.pipeDrawn.length") == 0)
        await pg.evaluate("(() => { const c = document.querySelector('#lStruct'); if (!c.checked) c.click(); })()"); await pg.wait_for_timeout(1500)
        drawn = await pg.evaluate("sfcT.pipeDrawn")
        check("switch on, Bottom view, Dana Point: the 2.3-mile sewer pipe is drawn", any(d["k"] == "sewer" and abs(d["mi"] - 2.27) < 0.03 for d in drawn), drawn)
        check("the switch's words name the pipes", "pipes" in await pg.evaluate("document.querySelector('#lStruct').parentElement.textContent"))
        check("zoom 14: the line says \"Sewer pipe\"", "Sewer pipe" in await labels(pg), await labels(pg))
        for mode in ("chart", "sat", "temps"):
            await go(pg, mode, 33.447, -117.689, 14)
            check(f"{mode} view: the pipes show", await pg.evaluate("sfcT.structShown()") and len(await pg.evaluate("sfcT.pipeDrawn")) > 0)
        await go(pg, "wind", 33.447, -117.689, 14)
        check("Wind view: hidden, like the wrecks", not await pg.evaluate("sfcT.structShown()"))
        await go(pg, "chart", 33.447, -117.689, 12)
        check("zoom 12: lines without the words", len(await pg.evaluate("sfcT.pipeDrawn")) > 0 and "Sewer pipe" not in await labels(pg), await labels(pg))
        await go(pg, "chart", 33.448, -117.6875, 15)
        xy = await pg.evaluate("(() => { const p = sfcT.map.latLngToContainerPoint([33.446503, -117.686559]), r = sfcT.map.getContainer().getBoundingClientRect(); return [r.left + p.x, r.top + p.y]; })()")
        await pg.mouse.click(xy[0] + 3, xy[1] + 2); await pg.wait_for_timeout(500)
        t = await pg.evaluate("(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; })()")
        check("a tap 3 pixels off the line says what it is, how long, how deep its far end, and that it's NOAA's chart",
              all(w in t for w in ("Sewer pipe", "2.3 miles", "110 ft", "NOAA", "Not for navigation")), t)
        await pg.evaluate("document.querySelector('#lStruct').click()"); await pg.wait_for_timeout(500)
        check("switch off: the lines go", not await pg.evaluate("sfcT.structShown()"))
        check("no script errors", pg.errs == [], pg.errs)
        pg2 = await page(block=True)
        await go(pg2, "gray", 33.447, -117.689, 14)
        await pg2.evaluate("document.querySelector('#lStruct').click()"); await pg2.wait_for_timeout(1500)
        t2 = await pg2.evaluate("(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; })()")
        check("a pipe file that won't load: no lines, a notice, and the wrecks and rocks still load",
              await pg2.evaluate("sfcT.pipeDrawn.length") == 0 and "pipe" in t2 and await pg2.evaluate("!!(sfcT.STRUCT && sfcT.STRUCT.items.length)"), t2)
        check("no script errors without the pipe file", pg2.errs == [], pg2.errs)
        await b.close()
if BASE: asyncio.run(browser())
else: print("SKIP the browser part (no address given)")

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
