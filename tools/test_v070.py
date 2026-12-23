"""v0.7.0: easier views, satellite photos, color default, model currents past the radar
- five view buttons with icons and words; a line about a view the first time it's picked
- quick tips on a phone's first visit, once, and again from Layers; the map key folds away with a tap and stays folded
- the Bottom map in color by default, people on the old gray default moved to color, dark gray kept
- Satellite asks USGS for photos from zoom 10 in, never below; Chart/Bottom don't
- at Cortes Bank the readout gives a model current, says so, and gives the day's check; inshore gaps still say no radar

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v070.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
import pathlib as _pl, re as _re, sys as _sys
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent)); from fresh import fresh_data
NEWEST = _re.search(r"const NEWS = \[\['[\d.]+', \['(.{12})", (_pl.Path(__file__).resolve().parent.parent / 'web' / 'app.js').read_text(encoding='utf-8')).group(1)   # first words of the newest What's new line
from pathlib import Path
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = Path("/tmp/v070_test"); SHOTS.mkdir(exist_ok=True)
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def mk():   # app.json served as if just built (tools/fresh.py): the Temps bar shows its source line, not the age warning
            c = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            await fresh_data(c); return c
        ctx = await mk(); await ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => false })")   # see first-visit help like a person
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs, reqs = [], []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        pg.on("request", lambda r: reqs.append(r.url))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(1800)

        # first visit: quick tips, the new view buttons, the color default
        check("tips_first_visit", await pg.is_visible("#tipsCard"))
        modes = await pg.eval_on_selector_all("#modes button", "b => b.map(x => [x.dataset.mode, x.querySelector('span').textContent, x.querySelector('i').textContent])")
        out["modes"] = modes
        check("five_views", [m[0] for m in modes] == ["chart", "gray", "sat", "temps", "wind"] and [m[1] for m in modes] == ["Chart", "Bottom", "Satellite", "Temps", "Wind"] and all(m[2] for m in modes), modes)
        box = await pg.eval_on_selector("#modes", "e => { const r = e.getBoundingClientRect(), t = document.querySelector('#tools').getBoundingClientRect(); return { right: r.right, toolsLeft: t.left }; }")
        check("views_fit_beside_zoom", box["right"] < box["toolsLeft"] - 4, box)   # v0.9.7: beside the round buttons (no zoom buttons on phones)
        state = json.loads(await pg.evaluate("localStorage.getItem('sfc.state')") or "{}")
        check("color_default", state.get("tone") == "relief" and await pg.evaluate("!document.querySelector('.leaflet-pane.leaflet-relief-pane').classList.contains('gray')"), state.get("tone"))   # Relief since v0.9.7
        await pg.click("#tipsOk"); await pg.wait_for_timeout(300)
        await pg.evaluate("localStorage.setItem('sfc.bkNudge', String(Date.now()))")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1800)
        check("tips_once", await pg.is_hidden("#tipsCard"))
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(400); await pg.click("#tipsOpen"); await pg.wait_for_timeout(400)
        check("tips_again_from_layers", await pg.is_visible("#tipsCard")); await pg.click("#tipsOk")

        # a line about the view the first time it's picked; the key folds and stays folded
        await pg.click("#modes [data-mode=chart]"); await pg.wait_for_timeout(300)
        check("view_line", "nautical chart" in (await pg.text_content("#toast") or ""), await pg.text_content("#toast"))
        # v0.7.1: the note sits under the view buttons and never blocks a tap (it covered Temps and Wind on an iPhone)
        geo = await pg.evaluate("""() => { const t = document.querySelector('#toast'), m = document.querySelector('#modes'), a = t.getBoundingClientRect(), b = m.getBoundingClientRect();
            return { under: t.classList.contains('under'), pe: getComputedStyle(t).pointerEvents, overlap: !(a.bottom <= b.top || a.top >= b.bottom || a.right <= b.left || a.left >= b.right) }; }""")
        check("note_not_over_buttons", geo["under"] and geo["pe"] == "none" and not geo["overlap"], geo)
        await pg.click("#modes [data-mode=wind]", timeout=3000); await pg.wait_for_timeout(300)
        check("next_view_tappable_right_away", await pg.evaluate("document.querySelector('#modes .on').dataset.mode") == "wind")
        await pg.click("#modes [data-mode=chart]"); await pg.wait_for_timeout(300)
        check("note_once_per_view", "nautical chart" not in (await pg.text_content("#toast") or "") or await pg.is_hidden("#toast"), await pg.text_content("#toast"))
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(300)
        # v0.9.7: the key starts folded; a tap opens it (and remembers), another folds it again
        KEY = "({ mini: document.querySelector('#legend').classList.contains('mini'), saved: JSON.parse(localStorage.getItem('sfc.state')).legMini, shown: [...document.querySelectorAll('#legend > *')].filter(e => getComputedStyle(e).display !== 'none').length })"
        start = await pg.evaluate(KEY); await pg.click("#legend"); await pg.wait_for_timeout(200); opened = await pg.evaluate(KEY)
        await pg.click("#legend"); await pg.wait_for_timeout(200); folded = await pg.evaluate(KEY)
        check("key_folds", start["mini"] and not opened["mini"] and opened["saved"] is False and folded["mini"] and folded["saved"] and folded["shown"] <= 2, [start, opened, folded])

        # satellite: USGS photos only from zoom 10 in
        await pg.evaluate(VIEW % (32.84, -117.29, 9)); await pg.wait_for_timeout(500); reqs.clear()
        await pg.click("#modes [data-mode=sat]"); await pg.wait_for_timeout(2500)
        low = [u for u in reqs if "nationalmap" in u and not "/tile/10/" in u]   # picking it zoomed out jumps to zoom 10, where photos start
        check("sat_zooms_to_10", await pg.evaluate("document.querySelector('.leaflet-tile-container') && true") and any("/tile/10/" in u for u in reqs), len(reqs))
        await pg.evaluate(VIEW % (32.84, -117.29, 13)); await pg.wait_for_timeout(4000)
        high = [u for u in reqs if "nationalmap" in u and "/tile/13/" in u]
        check("sat_not_below_10", not low, low[:2]); check("sat_photos_from_10", len(high) >= 4, len(high))
        tiles = await pg.evaluate("[...document.querySelectorAll('.leaflet-sat-pane canvas')].length")
        check("sat_tiles_drawn", tiles >= 4, tiles)
        await pg.screenshot(path=str(SHOTS / "satellite.png"))
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(800); reqs.clear()
        await pg.evaluate(VIEW % (32.80, -117.30, 12)); await pg.wait_for_timeout(2000)   # from 13 in, Bottom shows photos on land only (tools/test_v093.py)
        check("no_photos_in_bottom", not [u for u in reqs if "nationalmap" in u])

        # v0.7.2 Temps bar: temperature or water color, best guess or the latest satellite day, and where the map comes from
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1200)
        tb = await pg.evaluate("({ shown: !document.querySelector('#dayBar').hidden, note: document.querySelector('#tbNote').textContent, src: !document.querySelector('#tbSrc').hidden, days: !document.querySelector('#tbDays').hidden })")
        out["temps_bar"] = tb
        check("temps_bar_best_guess", tb["shown"] and tb["src"] and not tb["days"] and "buoys" in tb["note"], tb)
        await pg.click("#srcPick [data-src=sat]"); await pg.wait_for_timeout(1800)
        sat = await pg.evaluate("({ days: !document.querySelector('#tbDays').hidden, label: document.querySelector('#dayLabel').textContent, note: document.querySelector('#tbNote').textContent, legend: document.querySelector('#legend').textContent, on: document.querySelector('#srcPick .on').dataset.src })")
        out["temps_bar_sat"] = sat
        check("latest_satellite", sat["days"] and sat["on"] == "sat" and "% clear" in sat["label"] and "(newest)" in sat["note"] and sat["label"].split(" ·")[0] in sat["legend"], sat)
        await pg.click("#ovPick [data-ov=chl]"); await pg.wait_for_timeout(1200)
        chl = await pg.evaluate("({ ov: JSON.parse(localStorage.getItem('sfc.state')).ov, note: document.querySelector('#tbNote').textContent, src: !document.querySelector('#tbSrc').hidden, legend: document.querySelector('#legend').textContent })")
        out["water_color"] = chl
        check("water_color_one_tap", chl["ov"] == "chl" and "Sentinel-3" in chl["note"] and not chl["src"] and "chlorophyll" in chl["legend"], chl)
        await pg.click("#ovPick [data-ov=temp]"); await pg.wait_for_timeout(800)
        check("back_to_best_guess", await pg.evaluate("document.querySelector('#srcPick .on').dataset.src") == "best")
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(500)
        check("temps_bar_only_in_temps", await pg.is_hidden("#dayBar"))

        # currents: model at Cortes Bank, labeled, with the day's check; inshore gaps still say no radar
        cur = json.loads(Path("web/data/currents.json").read_text())
        model = next((g for g in cur["grids"] if g.get("model")), None)
        check("model_grid_in_data", model is not None and model.get("west") == -118.3)
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(300); await pg.click("#curMode [data-cur=now]"); await pg.click("#sheetClose"); await pg.wait_for_timeout(300)
        leg = await pg.text_content("#legend")
        check("legend_says_model", "model" in leg, leg[-120:])
        await pg.evaluate(VIEW % (32.43, -119.12, 11)); await pg.wait_for_timeout(2500)
        await pg.mouse.click(195, 470); await pg.wait_for_timeout(1500)
        rd = await pg.evaluate("(document.querySelector('#rdCur') || {}).textContent || ''")
        out["cortes"] = rd
        check("cortes_model_current", "model" in rd and " kn" in rd and "WCOFS" in rd and ("%" in rd or "Not enough radar" in rd), rd[:160])
        await pg.screenshot(path=str(SHOTS / "cortes.png"))
        await pg.click("#readout .x"); await pg.wait_for_timeout(300)
        check("no_errors", not errs, errs[:4])
        await ctx.close()

        # an old phone on the gray default moves to color; dark gray stays
        for old, want in (("gray", "relief"), ("dark", "relief")):   # v0.9.7: everyone below 0.9.7 moves to Relief once
            c2 = await mk(); await c2.add_init_script("Object.defineProperty(navigator, 'webdriver', { get: () => false })"); await c2.add_init_script(f"if (!localStorage.getItem('sfc.ver')) {{ localStorage.setItem('sfc.ver', JSON.stringify('0.6.9')); localStorage.setItem('sfc.state', JSON.stringify({{ mode: 'gray', tone: '{old}' }})); }}")
            p2 = await c2.new_page(); await p2.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await p2.wait_for_selector("body[data-ready='1']", timeout=45000)
            t = json.loads(await p2.evaluate("localStorage.getItem('sfc.state')"))["tone"]
            check(f"tone_{old}_to_{want}", t == want, t)
            if old == "gray":
                await p2.wait_for_timeout(2200)
                check("old_phone_no_tips", await p2.is_hidden("#tipsCard"))
                items = await p2.eval_on_selector_all("#newsList li", "l => l.map(x => x.textContent)")
                check("whats_new_card", await p2.is_visible("#newsCard") and 4 <= len(items) <= 6 and items[0].startswith(NEWEST) and not (await p2.text_content("#toast") or "").startswith("New:"), items)
                await p2.click("#newsOk"); check("whats_new_closes", await p2.is_hidden("#newsCard"))
            await c2.close()
        await b.close()
    print(json.dumps(out, indent=1, default=str))
    print(f"\n{len(fails)} failed: {fails}" if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

asyncio.run(run())
