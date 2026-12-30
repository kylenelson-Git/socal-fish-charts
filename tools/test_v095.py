"""v0.9.5: sharper depths near shore (USGS 1 m blended with NOAA), currents below the surface, a bait-boat icon, the crosshair
reaching the map's edges
- data/usgs.json lists the app's own depth tiles; zoom 14-15 load them (tiles/usgs/*.bin) instead of NOAA's, zoom 16 is made
  from the zoom-15 tile, and the grids decode to exactly what the pipeline wrote
- relief tiles over them are redrawn from the same grid (canvas, not NOAA's picture); elsewhere NOAA's pictures as before
- a missing or broken tile falls back to NOAA's, with no errors
- a tapped depth says "USGS 1 m survey" where it came from those tiles
- Layers: the current depth picker (Surface, 50, 100, 200 ft) appears when currents.json has the model's depth grids; picking
  100 ft draws hollow model arrows, the key says so, and a tap shows the currents below the surface
- bait barges: a drawn bait boat on the map and in Layers, no squid
- zoomed out to 10, the crosshair (the middle of the screen) can reach 34.05 N (Santa Monica Bay)
- swordfish and 13 more fish (black sea bass, vermilion, bocaccio, other rockfish, lingcod, whitefish, triggerfish, barracuda,
  opah, spotted bay bass, bonefish, striped bass, Chinook and coho): a button each in five groups with the right depth or
  temperature band and CDFW's rule in the tip; all are plan fish and log species; black sea bass is release-only in the plan
  and the log

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v095.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, math, re, sys, pathlib, zlib
from zoneinfo import ZoneInfo
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
from target_species import enable_targets
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "bands", "cross": False, "cur": "off", "legMini": True, "port": 3, "places": False, "hard": False, "struct": False, "high": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
LJ = (32.849, -117.281)   # La Jolla's reefs: built tiles

def read_bin(p):
    b = open(p, "rb").read(); assert b[:4] == b"SFD1"
    d = np.frombuffer(zlib.decompress(b[4:]), "<i2").astype(np.int64).reshape(258, 258)
    first = np.cumsum(d[:, 0]); q = np.cumsum(np.c_[first, d[:, 1:]], axis=1); return ((q + 32768) % 65536 - 32768).astype(np.int16)

def tile_of(lat, lon, z):
    n = 2 ** z; return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

async def new_page(p, routes=None):
    b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await fresh_data(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}")
    for pat, h in (routes or []): await ctx.route(pat, h)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs, reqs = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
    pg.on("request", lambda r: reqs.append(r.url))
    await enable_targets(pg)
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
    return b, pg, errs, reqs

async def run():
    ix = json.load(open(ROOT / "web/data/usgs.json")); built = {(r[0], r[1]) for r in ix["tiles"]}
    x14, y14 = tile_of(*LJ, 14); check("index_has_la_jolla", (x14, y14) in built, (x14, y14))
    async with async_playwright() as p:
        b, pg, errs, reqs = await new_page(p)
        check("index_loaded", await pg.evaluate(f"!!SFCDepth.usgsOf(14, {x14}, {y14})"))
        # ----- zoom 15 over La Jolla: the app's own tiles, relief redrawn from them -----
        reqs.clear(); await pg.evaluate(VIEW % (LJ[0], LJ[1], 15)); await pg.wait_for_timeout(7000)
        st = await pg.evaluate("""() => { const out = { covered: 0, usgs: 0, reliefCanvas: 0, reliefImgCovered: 0, keys: [] };
          for (const k in sfcT.depthL._tiles) { const c = sfcT.depthL._tiles[k].coords; if (SFCDepth.usgsOf(c.z, c.x, c.y)) { out.covered++; if (SFCDepth.isUsgs(c.z, c.x, c.y)) out.usgs++; out.keys.push([c.z, c.x, c.y, SFCDepth.noaaUrl(c.z, c.x, c.y)]); } }
          for (const k in sfcT.relief._tiles) { const t = sfcT.relief._tiles[k], c = t.coords; if (SFCDepth.usgsOf(c.z, c.x, c.y)) { if (t.el.tagName === 'CANVAS') out.reliefCanvas++; else out.reliefImgCovered++; } }
          return out; }""")
        noaa_for_covered = [k for k in st["keys"] if any(u.startswith(k[3][:200]) for u in reqs)]
        mine = [u for u in reqs if "/tiles/usgs/" in u]
        out["z15"] = {k: v for k, v in st.items() if k != "keys"}; out["z15_requests"] = len(mine)
        check("z15_uses_own_tiles", st["covered"] >= 4 and st["usgs"] == st["covered"] and len(mine) >= 4, (st, len(mine)))
        check("z15_no_noaa_depth_for_covered", not noaa_for_covered, noaa_for_covered[:2])
        check("z15_relief_redrawn", st["reliefCanvas"] >= 4 and st["reliefImgCovered"] == 0, st)
        # the grid in the app is exactly the file
        x15, y15 = tile_of(*LJ, 15); f = ROOT / f"web/tiles/usgs/15/{x15}/{y15}.bin"
        if f.exists():
            want = read_bin(f); got = await pg.evaluate(f"(() => {{ const g = SFCDepth.peek(15, {x15}, {y15}); return g ? Array.from(g.filter((v, i) => i % 997 === 0)) : null; }})()")
            check("decodes_exactly", got is not None and list(want.ravel()[::997]) == got, (got[:5] if got else None, list(want.ravel()[::997][:5])))
        else: check("decodes_exactly", False, f"no file {f}")
        relief_px = await pg.evaluate("""() => { let n = 0, gray = 0; for (const k in sfcT.relief._tiles) { const t = sfcT.relief._tiles[k]; if (t.el.tagName !== 'CANVAS' || !t.el.width) continue;
            const d = t.el.getContext('2d').getImageData(0, 0, t.el.width, t.el.height).data; for (let i = 0; i < d.length; i += 4 * 101) { n++; if (Math.abs(d[i] - d[i + 1]) < 3 && Math.abs(d[i + 1] - d[i + 2]) < 3) gray++; } } return { n, gray }; }""")
        check("relief_canvas_painted_gray_hillshade", relief_px["n"] > 500 and relief_px["gray"] / relief_px["n"] > .5, relief_px)
        await pg.screenshot(path="/tmp/v095_lj15.png")
        # ----- zoom 16: made from the zoom-15 tile -----
        reqs.clear(); await pg.evaluate(VIEW % (LJ[0], LJ[1], 16)); await pg.wait_for_timeout(5000)
        z16 = await pg.evaluate("""() => { let cov = 0, ok = 0; for (const k in sfcT.depthL._tiles) { const c = sfcT.depthL._tiles[k].coords; if (c.z === 16 && SFCDepth.usgsOf(16, c.x, c.y)) { cov++; if (SFCDepth.isUsgs(16, c.x, c.y)) ok++; } } return { cov, ok }; }""")
        cov16 = await pg.evaluate("""() => { const o = []; for (const k in sfcT.depthL._tiles) { const c = sfcT.depthL._tiles[k].coords; if (c.z === 16 && SFCDepth.usgsOf(16, c.x, c.y)) o.push(SFCDepth.noaaUrl(16, c.x, c.y)); } return o; }""")
        z16_noaa = [u for u in reqs if any(u.startswith(n[:200]) for n in cov16)]
        check("z16_from_parent", z16["cov"] >= 4 and z16["ok"] == z16["cov"], z16)
        check("z16_no_noaa_depth_for_covered", not z16_noaa, len(z16_noaa))
        # tapped depth says where it came from
        await pg.touchscreen.tap(195, 470); await pg.wait_for_timeout(1500)
        rd = await pg.evaluate("document.querySelector('#rdDepth') ? document.querySelector('#rdDepth').textContent : ''"); out["readout_depth"] = rd   # the source sits under More (v0.10)
        check("readout_names_usgs", "USGS 1 m survey" in rd and re.search(r"\d+ ft", rd), rd)
        if await pg.evaluate("!!document.querySelector('#readout .pos .x')"): await pg.click("#readout .pos .x")
        # offline lists use the same addresses
        u = await pg.evaluate(f"SFCDepth.tileUrl(15, {x15}, {y15})"); check("offline_url_absolute_own_tile", u.startswith("http") and u.endswith(f"/tiles/usgs/15/{x15}/{y15}.bin"), u)
        # ----- elsewhere (9 Mile Bank, deep): NOAA as before -----
        reqs.clear(); await pg.evaluate(VIEW % (32.62, -117.42, 15)); await pg.wait_for_timeout(4000)
        far = await pg.evaluate("""() => { let n = 0, own = 0; for (const k in sfcT.depthL._tiles) { const c = sfcT.depthL._tiles[k].coords; n++; if (SFCDepth.usgsOf(c.z, c.x, c.y)) own++; } return { n, own }; }""")
        check("deep_water_uses_noaa", far["n"] > 0 and any("pixelType=S16" in u for u in reqs), (far, len(reqs)))
        # ----- bait boat (Dec 28: Kyle's color bait boat drawing, img.baitboat) -----
        await pg.evaluate(VIEW % (32.715, -117.23, 13)); await pg.wait_for_timeout(2500)
        bait = await pg.evaluate("""() => ({ markers: document.querySelectorAll('.baiticon .bm img.baitboat').length, squid: [...document.querySelectorAll('.baiticon .bm')].some(e => e.textContent.includes('🦑')),
          label: !!document.querySelector('#lBait').parentElement.querySelector('img.baitboat'), labelSquid: document.querySelector('#lBait').parentElement.textContent.includes('🦑'),
          box: document.querySelector('#baitBox h2') ? !!document.querySelector('#baitBox h2 img.baitboat') : null })""")
        check("bait_boat_icon", bait["markers"] >= 1 and not bait["squid"] and bait["label"] and not bait["labelSquid"] and bait["box"] in (True, None), bait)
        await pg.screenshot(path="/tmp/v095_bait.png")
        # ----- currents below the surface -----
        await pg.evaluate(VIEW % (32.62, -117.45, 11)); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(800)
        vis = await pg.evaluate("!document.querySelector('#curDepth').hidden && document.querySelectorAll('#curDepth button').length === 4")
        check("depth_picker_shown", vis)
        await pg.evaluate("document.querySelector('#curDepth [data-depth=\"100\"]').click()"); await pg.wait_for_timeout(2500)
        cd = await pg.evaluate("""() => ({ depth: JSON.parse(localStorage.getItem('sfc.state') || '{}').curDepth ?? sfcT.S.curDepth, on: document.querySelector('#curDepth [data-depth=\"100\"]').classList.contains('on'),
          note: document.querySelector('#curDepthNote').hidden ? '' : document.querySelector('#curDepthNote').textContent, key: (document.querySelector('.lg.cur') || {}).textContent || '' })""")
        out["depth_ui"] = cd
        check("depth_100_picked", cd["on"] and "100 ft" in cd["key"] and "model" in cd["key"] and "not measurements" in cd["note"], cd)
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'closed'"); await pg.wait_for_timeout(1500)
        arrows = await pg.evaluate("""() => { let n = 0; for (const c of document.querySelectorAll('.leaflet-cur-pane canvas')) { if (!c.width) continue; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4 * 53) if (d[i] > 0) n++; } return n; }""")
        check("depth_arrows_drawn", arrows > 50, arrows)
        await pg.screenshot(path="/tmp/v095_cur100.png")
        await pg.touchscreen.tap(195, 430); await pg.wait_for_timeout(1500)
        deep = await pg.evaluate("document.querySelector('#rdCurDeep') ? document.querySelector('#rdCurDeep').innerText : ''"); out["readout_below"] = deep
        check("readout_currents_below", re.search(r"50 ft .*100 ft .*200 ft", deep.replace("\n", " ")) and "model" in deep, deep)
        if await pg.evaluate("!!document.querySelector('#readout .pos .x')"): await pg.click("#readout .pos .x")
        # ----- swordfish: a preset, a plan fish and a log species -----
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'half'"); await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(600)
        has_btn = await pg.evaluate("!!document.querySelector('[data-preset=\"swordfish\"]')")
        if has_btn: await pg.evaluate("document.querySelector('[data-preset=\"swordfish\"]').click()"); await pg.wait_for_timeout(1500)
        sw = await pg.evaluate("({ S: sfcT.S.preset, dMin: sfcT.S.dMin, dMax: sfcT.S.dMax, band: sfcT.S.dBand, tip: (document.querySelector('#tipText') || document.querySelector('.tip') || {}).textContent || document.body.innerText.match(/1,000.2,500 ft[^\\n]*/)?.[0] || '', fish: [...document.querySelectorAll('#planFish option')].map(o => o.value) })")
        out["swordfish"] = {k: (v if k != "fish" else len(v)) for k, v in sw.items()}
        check("swordfish_preset", has_btn and sw["S"] == "swordfish" and sw["dMin"] == 1000 and sw["dMax"] == 2500 and sw["band"], sw)
        src = open(ROOT / "web/app.js", encoding="utf-8").read()
        check("swordfish_rule_and_plan", "CDFW: 2 swordfish, no size limit, open all year." in src and "'Swordfish': { t: null, m: [7, 12]" in src and "'Striped marlin', 'Swordfish'," in src)
        # ----- 13 more fish (Dec 6): a button each, in groups, the right band and CDFW's rule in the tip -----
        in26 = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date() <= dt.date(2026, 12, 31)   # the deep-reef bands follow the 50 fm rule while it's in force
        deep = lambda after: 300 if in26 else after
        WANT = {   # preset: (depth band or None, temperature band or None, words the tip must carry)
            "blackseabass": ((30, 150), None, "take is prohibited"), "whitefish": ((60, 300), None, "10 ocean whitefish"),
            "triggerfish": ((15, 120), None, "no triggerfish rule"), "spottedbass": ((3, 30), None, "5 bass combined"),
            "bonefish": ((1, 15), None, "no bonefish rule"), "stripedbass": ((3, 30), None, "2 striped bass, no minimum size"),
            "vermilion": ((deep(150), 600), None, "no more than 2 vermilion" if in26 else "2027"),
            "bocaccio": ((deep(250), 800), None, "no separate limit" if in26 else "2027"),
            "lingcod": ((deep(100), 600), None, "2 lingcod, 22 in minimum" if in26 else "2027"),
            "rockfish": ((deep(100), 600), None, "Every rockfish except vermilion and bocaccio"),
            "barracuda": (None, (62, 72), "28 in minimum"), "opah": (None, (60, 68), "no opah rule"),
            "chinook": (None, (50, 56), "salmon"), "coho": (None, (50, 56), "may not be taken or kept"),
        }
        got, bad = {}, []
        for k, (db, tb, words) in WANT.items():
            ok = await pg.evaluate(f"(() => {{ const b = document.querySelector('[data-preset=\"{k}\"]'); if (!b) return false; b.click(); return true; }})()")
            await pg.wait_for_timeout(250)
            s = await pg.evaluate("({ p: sfcT.S.preset, mode: sfcT.S.mode, dBand: sfcT.S.dBand, dMin: sfcT.S.dMin, dMax: sfcT.S.dMax, tBand: sfcT.S.tBand, tMin: sfcT.S.tMin, tMax: sfcT.S.tMax, tip: document.querySelector('#tip').textContent })")
            good = ok and s["p"] == k and words in s["tip"] and "CDFW" in s["tip"]
            if db: good = good and s["dBand"] and (s["dMin"], s["dMax"]) == db
            if tb: good = good and s["mode"] == "temps" and s["tBand"] and (s["tMin"], s["tMax"]) == tb
            got[k] = "ok" if good else {**s, "tip": s["tip"][-160:]}
            if not good: bad.append(k)
        out["new_fish"] = got; check("new_fish_presets", not bad, {k: got[k] for k in bad})
        grp = await pg.evaluate("[...document.querySelectorAll('#presets h3.chipgrp')].map(h => h.textContent + ':' + h.nextElementSibling.querySelectorAll('button').length)")
        out["groups"] = grp; check("species_in_groups", len(grp) == 5 and sum(int(g.split(":")[-1]) for g in grp) == 27, grp)
        check("other_rockfish_label", (await pg.evaluate("document.querySelector('[data-preset=\"rockfish\"]').textContent")) == "Other rockfish")
        names = ["Black sea bass", "Vermilion rockfish", "Bocaccio", "Spotted bay bass", "Bonefish", "Striped bass", "Chinook salmon", "Coho salmon", "Triggerfish", "Opah", "Lingcod", "Whitefish", "Barracuda"]
        plan_fish = await pg.evaluate("[...document.querySelectorAll('#planFish option')].map(o => o.value)")
        check("new_fish_in_plan", all(n in plan_fish for n in names), [n for n in names if n not in plan_fish])
        # the plan says black sea bass can't be kept
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        await pg.select_option("#planFish", "Black sea bass"); await pg.click("#planGo")
        for _ in range(100):
            t = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
            if "Black sea bass" in t and "WHERE" in t.upper(): break
            await pg.wait_for_timeout(200)
        out["plan_bsb"] = t[:200]; check("plan_says_bsb_release_only", "⛔" in t and "sea bass isn’t allowed in California" in t, t[:400])
        # bay fish from Point Loma: the plan finds the South Bay flats (a public bay mark), with the bass rule
        await pg.select_option("#planFish", "Spotted bay bass")
        for _ in range(100):
            t = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
            if "Spotted bay bass" in t and "WHERE" in t.upper(): break
            await pg.wait_for_timeout(200)
        out["plan_bay"] = t[t.upper().find("WHERE"):][:160]; check("plan_finds_bay_flats", "South Bay flats" in t and "5 bass combined" in t, t[-500:])
        # the catch log: black sea bass is logged as released, and says why; marking it kept turns the note red
        await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_selector("#logForm:not([hidden])")
        chips = await pg.evaluate("[...document.querySelectorAll('#lfSpecies button[data-s]')].map(b => b.dataset.s)")
        check("new_fish_in_log", all(n in chips for n in names), [n for n in names if n not in chips])
        await pg.click("#lfSpecies [data-s='Black sea bass']"); await pg.wait_for_timeout(200)
        lg = await pg.evaluate("({ kept: document.querySelector('#lfKept button.on')?.dataset.k, note: document.querySelector('#lfNoKeep').hidden ? '' : document.querySelector('#lfNoKeep').textContent })")
        await pg.click("#lfKept [data-k=kept]"); await pg.wait_for_timeout(200)
        warn = await pg.evaluate("document.querySelector('#lfNoKeep').classList.contains('warn') && !document.querySelector('#lfNoKeep').hidden")
        await pg.click("#lfSpecies [data-s='Halibut']"); await pg.wait_for_timeout(200)
        gone_note = await pg.evaluate("document.querySelector('#lfNoKeep').hidden")
        out["log_bsb"] = {**lg, "warn": warn, "gone": gone_note}
        check("log_bsb_released_with_note", lg["kept"] == "released" and "sea bass isn’t allowed in California" in lg["note"] and warn and gone_note, out["log_bsb"])
        await pg.click("#lfClose"); await pg.wait_for_timeout(300)
        # ----- the crosshair reaches the top of the map's area, zoomed out -----
        await pg.evaluate(VIEW % (34.0, -118.6, 10)); await pg.wait_for_timeout(800); await pg.evaluate(VIEW % (34.09, -118.6, 10)); await pg.wait_for_timeout(1500)   # zoom out, then pan up
        c = await pg.evaluate("sfcT.map.getCenter().lat"); check("crosshair_reaches_north_edge", c >= 34.05, c)
        await pg.evaluate(VIEW % (29.95, -117.0, 10)); await pg.wait_for_timeout(1000)
        c2 = await pg.evaluate("sfcT.map.getCenter().lat"); check("crosshair_reaches_south_edge", c2 <= 30.0, c2)
        check("no_errors", not errs, errs[:5])
        await b.close()
        # ----- a missing tile: NOAA's instead, quietly -----
        x15b, y15b = tile_of(*LJ, 15)
        async def gone(route): await route.fulfill(status=404, body="nope")
        b, pg, errs, reqs = await new_page(p, [(f"**/tiles/usgs/15/{x15b}/{y15b}.bin", gone)])
        await pg.evaluate(VIEW % (LJ[0], LJ[1], 15)); await pg.wait_for_timeout(6000)
        fb = await pg.evaluate(f"({{ grid: !!SFCDepth.peek(15, {x15b}, {y15b}), own: SFCDepth.isUsgs(15, {x15b}, {y15b}) }})")
        check("missing_tile_falls_back_to_noaa", fb["grid"] and not fb["own"], fb)
        check("fallback_no_page_errors", not [e for e in errs if "depth tile" not in e], errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails)
    return 1 if fails else 0

if __name__ == "__main__": sys.exit(asyncio.run(run()))
