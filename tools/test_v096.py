"""v0.9.6 review fixes
- currents on: a quick depth switch (Surface, 50, 100, 200 ft) beside the current button; picking 100 ft switches the arrows
  and the Layers chips with it; it steps aside while a tap readout is open and goes away when the arrows are off
- a tapped current says it's HF radar (and how old, once that's 2 h or more); the depth note scores the model offshore and
  across all the radar's water
- the screen-size test line at the bottom of Layers is hidden; the spot list never says "current cross-current"
- Today's plan: fish grouped like the Layers buttons, "In your log" first; Rockfish shows as "Other rockfish"
- Today: the Save for offline note sits under its checklist, before the whole-map button; the catch log's empty state points
  at the orange fish button and its fine print waits for the first catch
- zoomed in close (14+) the rock layer is at 55%, farther out 100%
- on a wide screen the warning pill stays compact; no page errors

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v096.py http://127.0.0.1:8796/
"""
import asyncio, json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 3, "places": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"

async def page(p, w=390, h=844, test=True):
    b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = await b.new_context(service_workers="block", viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=w < 600, has_touch=w < 600, timezone_id="America/Los_Angeles")
    await fresh_data(ctx)
    seed = f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1');" + (" localStorage.setItem('sfc.test', '1');" if test else "")
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); {seed} }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
    return b, pg, errs

PICK = """() => { const p = document.querySelector('#curPick'), b = document.querySelector('#btnCur').getBoundingClientRect(), r = p.getBoundingClientRect();
  return { shown: !p.hidden, n: p.querySelectorAll('button[data-depth]').length, on: [...p.querySelectorAll('button[data-depth].on')].map(x => x.dataset.depth), right: r.right, btnLeft: b.left,
    dy: Math.abs((r.top + r.height / 2) - (b.top + b.height / 2)), left: r.left }; }"""

async def run():
    async with async_playwright() as p:
        b, pg, errs = await page(p)
        await pg.evaluate(VIEW % (32.85, -117.75, 10)); await pg.wait_for_timeout(1500)
        hasDeep = await pg.evaluate("fetch('data/currents.json').then(r => r.json()).then(d => d.grids.some(g => g.depthFt))")
        check("data_has_depth_grids", hasDeep)
        k0 = await pg.evaluate(PICK); check("no_switch_while_arrows_off", not k0["shown"], k0)
        await pg.evaluate("document.querySelector('#btnCur').click()"); await pg.wait_for_timeout(1500)
        k1 = await pg.evaluate(PICK); out["pick_on"] = k1
        check("switch_beside_the_button", k1["shown"] and k1["n"] == 4 and k1["right"] <= k1["btnLeft"] and k1["dy"] < 6 and k1["left"] >= 0 and k1["on"] == ["0"], k1)
        FOLD = "(() => { const p = document.querySelector('#curPick'), m = document.querySelector('#cpMini'); return { open: p.classList.contains('open'), rows: [...p.querySelectorAll('.cprow')].some(r => getComputedStyle(r).display !== 'none'), pill: getComputedStyle(m).display !== 'none' ? m.textContent : '' }; })()"
        f0 = await pg.evaluate(FOLD); check("folded_to_a_pill", not f0["open"] and not f0["rows"] and f0["pill"].startswith("Now"), f0)   # v0.18
        await pg.click("#cpMini"); await pg.wait_for_timeout(300); f1 = await pg.evaluate(FOLD); check("pill_opens_the_rows", f1["open"] and f1["rows"] and not f1["pill"], f1)
        await pg.click('#curPick [data-depth="100"]'); await pg.wait_for_timeout(1500)
        f2 = await pg.evaluate(FOLD); check("a_pick_folds_it_and_says_so", not f2["open"] and not f2["rows"] and "100 ft" in f2["pill"], f2)
        st = await pg.evaluate("({ d: sfcT.S.curDepth, pick: [...document.querySelectorAll('#curPick button[data-depth].on')].map(x => x.dataset.depth), layers: [...document.querySelectorAll('#curDepth button.on')].map(x => x.dataset.depth), key: (document.querySelector('.lg.cur') || {}).textContent || '' })")
        out["pick_100"] = st; check("picking_100_switches_everything", st["d"] == 100 and st["pick"] == ["100"] and st["layers"] == ["100"] and "100 ft" in st["key"], st)
        # a tap readout: the switch steps aside, and the readout names the radar
        await pg.evaluate(VIEW % (32.70, -117.40, 12)); await pg.wait_for_timeout(2000)
        await pg.mouse.click(195, 300); await pg.wait_for_timeout(3000)
        rd = await pg.evaluate("({ open: !document.querySelector('#readout').hidden, cur: (document.querySelector('#rdCur') || {}).textContent || '', deep: (document.querySelector('#rdCurDeep') || {}).innerText || '', note: document.querySelector('#curDepthNote').textContent })")
        out["readout"] = rd; k2 = await pg.evaluate(PICK)
        check("switch_hides_under_readout", rd["open"] and not k2["shown"], k2)
        check("readout_says_hf_radar", re.search(r"HF radar, last (hour|[23] h) to", rd["cur"]) or "model" in rd["cur"], rd["cur"])
        check("depth_note_scores_offshore_and_all", "% across all the radar’s water today" in rd["note"] and "out past the islands" in rd["note"], rd["note"])
        await pg.evaluate("document.querySelector('#readout .x').click()"); await pg.wait_for_timeout(800)
        check("switch_back_after_readout", (await pg.evaluate(PICK))["shown"])
        await pg.evaluate("document.querySelector('#btnCur').click()"); await pg.wait_for_timeout(800)
        check("switch_gone_with_arrows_off", not (await pg.evaluate(PICK))["shown"])
        # rock: lighter when zoomed in close
        RK = "(() => { const t = [...document.querySelectorAll('.leaflet-depth-pane img, .leaflet-pane img')].find(i => i.src.includes('/tiles/rock/')); return t ? t.closest('.leaflet-layer').style.opacity : null; })()"
        await pg.evaluate(VIEW % (32.849, -117.281, 12)); await pg.wait_for_timeout(2500); o12 = await pg.evaluate(RK)
        await pg.evaluate(VIEW % (32.849, -117.281, 15)); await pg.wait_for_timeout(3000); o15 = await pg.evaluate(RK)
        out["rock_opacity"] = [o12, o15]; check("rock_lighter_zoomed_in", o12 in ("1", "") and o15 == "0.55", [o12, o15])
        # Satellite: the photo fades out over deep water (no dark squares with seams offshore), stays on land
        await pg.evaluate("document.querySelector('#modes [data-mode=sat]').click()"); await pg.evaluate(VIEW % (33.36, -117.62, 12)); await pg.wait_for_timeout(6000)
        sat = await pg.evaluate("""() => { const map = sfcT.map, out = { deep: [], land: [] };
          for (const cv of document.querySelectorAll('.leaflet-sat-pane canvas')) {
            const r = cv.getBoundingClientRect(); if (!cv.width || r.width < 50) continue;
            const x2 = cv.getContext('2d'), probe = (fx, fy) => { const ll = map.containerPointToLatLng([r.left + fx * r.width, r.top + fy * r.height - map.getContainer().getBoundingClientRect().top]); return { a: x2.getImageData(Math.floor(fx * 255), Math.floor(fy * 255), 1, 1).data[3], ll: [ll.lat, ll.lng] }; };
            for (const [fx, fy] of [[.5, .5], [.25, .25], [.75, .75], [.25, .75], [.75, .25]]) { const s = probe(fx, fy); (s.ll[1] < -117.66 && s.ll[0] < 33.38 ? out.deep : s.ll[0] > 33.47 ? out.land : []).push(s.a); }
          } return out; }""")
        out["sat_alpha"] = {k: v[:8] for k, v in sat.items()}
        check("sat_photo_fades_over_deep_water", sat["deep"] and max(sat["deep"]) == 0 and (not sat["land"] or max(sat["land"]) > 200), out["sat_alpha"])
        await pg.evaluate("document.querySelector('#modes [data-mode=gray]').click()"); await pg.wait_for_timeout(800)
        # panels
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'"); await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(500)
        check("screen_line_gone", await pg.evaluate("!document.querySelector('#scr')"))
        await pg.evaluate("document.querySelector('.tabs [data-tab=spots]').click()"); await pg.wait_for_timeout(1200)
        sp = await pg.evaluate("document.querySelector('#p-spots').innerText")
        check("no_current_cross_current", "current cross-current" not in sp.lower(), [l for l in sp.split("\n") if "cross" in l.lower()][:3])
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        pf = await pg.evaluate("({ groups: [...document.querySelectorAll('#planFish optgroup')].map(g => g.label), first: document.querySelector('#planFish option').value, rock: (() => { const o = document.querySelector('#planFish option[value=\"Rockfish\"]'); return o ? o.textContent : null; })() })")
        out["plan_fish"] = pf
        check("plan_fish_grouped", pf["first"] == "best" and pf["groups"][:5] == ["Offshore", "Coast, kelp and islands", "Deep reef", "Bays and surf", "Cold water (rare this far south)"] and pf["rock"] == "Other rockfish", pf)
        order = await pg.evaluate("(() => { const ps = [...document.querySelectorAll('#boatBox p.fine')], w = document.querySelector('#wholeGo'); const n = ps.find(x => /Save for offline/.test(x.textContent)); return n && (n.compareDocumentPosition(w) & Node.DOCUMENT_POSITION_FOLLOWING) ? 'ok' : 'wrong'; })()")
        check("offline_note_under_its_button", order == "ok", order)
        if await pg.query_selector("#hlog"):   # v0.33: the old catch log is Log book's Patterns tab (the page has its own empty state, tools/test_logbook.py)
            await pg.evaluate("location.hash = 'log'"); await pg.wait_for_timeout(800); await pg.click(".hlogtabs [data-lt=patterns]"); await pg.wait_for_timeout(800)
        else: await pg.evaluate("document.querySelector('.tabs [data-tab=log]').click()"); await pg.wait_for_timeout(800)
        lg = await pg.evaluate("({ empty: document.querySelector('#p-log').innerText, about: document.querySelector('#logAbout').hidden })")
        check("log_empty_points_at_the_button", "orange" in lg["empty"] and "🐟" in lg["empty"] and lg["about"], lg["empty"][:200])
        check("no_page_errors", not errs, errs[:3])
        await b.close()
        # a wide screen: the warning pill stays compact
        b, pg, errs = await page(p, 1280, 800, test=False)
        wd = await pg.evaluate("(() => { const s = document.querySelector('#stamp').getBoundingClientRect(), h = document.querySelector('#top').getBoundingClientRect(); return { stamp: s.width, header: h.width, scr: !document.querySelector('#scr') }; })()")
        out["wide"] = wd; check("pill_compact_on_wide_screens", wd["stamp"] <= wd["header"] * 0.6, wd)
        check("screen_line_hidden_normally", wd["scr"])
        check("no_page_errors_wide", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails)
    return 1 if fails else 0

if __name__ == "__main__": sys.exit(asyncio.run(run()))
