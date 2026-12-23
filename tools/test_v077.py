"""v0.7.7: an options bar for the Bottom view, more bottom maps, and one-tap extras in Temps
- Bottom view shows a bar above the tabs: a row of map styles (Blue, Depth colors, Sharp, Gray, Dark) and a row of extras
  (depth highlight, high spots, steep edges, rocky bottom, wrecks and reefs); other views don't show it
- Sharp asks NOAA's depth service for a side-lit hillshade; Depth colors shades every depth range on the phone and puts
  the ranges in the key; Blue goes back to the color relief
- the extras are the Layers checkboxes by another door: both stay in step
- Temps bar: Breaks, Degree lines, Highlight and Fit colors buttons; the "where it comes from" line is one line until tapped
- the bars stay clear of the round buttons and the tab bar

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v077.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import pathlib as _pl, sys as _sys
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent)); from fresh import fresh_data

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": False, "port": 0}
ST = "JSON.parse(localStorage.getItem('sfc.state'))"

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)   # app.json as if just built: an old committed copy would put the age warning on the Temps bar
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs, reqs = [], []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        pg.on("request", lambda r: reqs.append(r.url))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(1500)
        await pg.evaluate(VIEW % (32.86, -117.33, 12)); await pg.wait_for_timeout(3000)

        # the bar: in Bottom view only, two rows, clear of the buttons and the tabs
        bar = await pg.evaluate("""() => { const R = s => document.querySelector(s).getBoundingClientRect(), a = R('#botBar'), t = R('#tools'), s = R('#sheet');
            return { shown: !document.querySelector('#botBar').hidden, styles: [...document.querySelectorAll('#botStyle button')].map(b => b.textContent + (b.classList.contains('on') ? '*' : '')),
              opts: [...document.querySelectorAll('#botOpts button')].map(b => b.textContent), right: a.right, toolsLeft: t.left, bottom: a.bottom, sheetTop: s.top, h: Math.min(...[...document.querySelectorAll('#botBar .optrow button')].filter(b => !b.hidden).map(b => b.offsetHeight)) }; }""")
        out["bar"] = bar
        check("bottom_bar_shows", bar["shown"] and bar["styles"] == ["Relief", "Blue*", "Depth colors", "Sharp", "Gray"] and len(bar["opts"]) == 8 and bar["opts"][0] == "🐚 Bottom type" and any(o.startswith("Highlight ") for o in bar["opts"]), bar)   # v0.9.7 styles and extras
        check("bar_clear_of_buttons_and_tabs", bar["right"] <= bar["toolsLeft"] and bar["bottom"] <= bar["sheetTop"] and bar["h"] >= 34, bar)
        for m in ("chart", "sat", "temps", "wind"):
            await pg.click(f"#modes [data-mode={m}]"); await pg.wait_for_timeout(400)
            check(f"no_bottom_bar_in_{m}", await pg.evaluate("document.querySelector('#botBar').hidden"))
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(800)

        # styles
        reqs.clear(); await pg.click("#botStyle [data-tone=sharp]"); await pg.wait_for_timeout(3500)
        check("sharp_asks_for_hillshade", any("DEM_global_mosaic/ImageServer/exportImage" in u and "Hillshade" in u and "ColorHillshade" not in u for u in reqs) and (await pg.evaluate(ST))["tone"] == "sharp", len(reqs))
        reqs.clear(); await pg.click("#botStyle [data-tone=bands]"); await pg.wait_for_timeout(4000)
        key = await pg.inner_text("#legend")
        px = await pg.evaluate("""() => { const PAL = new Set(['232,69,44', '242,138,46', '242,201,76', '163,220,74', '63,191,138', '58,160,216', '47,95,208', '43,47,143']); let n = 0; for (const c of document.querySelectorAll('.leaflet-depth-pane canvas')) { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 0; i < d.length; i += 4 * 97) if (d[i + 3] === 140 && PAL.has(d[i] + ',' + d[i + 1] + ',' + d[i + 2])) n++; } return n; }""")
        check("depth_colors_shade_the_water", px > 2000 and "Depth, feet" in key and "300" in key and "1200" in key, (px, key[:80]))
        check("layers_tone_in_step", await pg.evaluate("document.querySelector('#tones .on').dataset.tone") == "bands")
        await pg.click("#modes [data-mode=sat]"); await pg.wait_for_timeout(1500)
        px2 = await pg.evaluate("""() => { const PAL = new Set(['232,69,44', '242,138,46', '242,201,76', '163,220,74', '63,191,138', '58,160,216', '47,95,208', '43,47,143']); let n = 0; for (const c of document.querySelectorAll('.leaflet-depth-pane canvas')) { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 0; i < d.length; i += 4 * 97) if (d[i + 3] === 140 && PAL.has(d[i] + ',' + d[i + 1] + ',' + d[i + 2])) n++; } return n; }""")
        check("depth_colors_only_in_bottom", px2 < 50, px2)
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(800)
        reqs.clear(); await pg.click("#botStyle [data-tone=color]"); await pg.wait_for_timeout(2500)
        srcs = await pg.evaluate("[...document.querySelectorAll('.leaflet-relief-pane img')].map(i => i.src).filter(u => u.includes('DEM_global_mosaic_hillshade'))")   # (tiles seen earlier come from the browser's memory cache, with no request)
        check("blue_back", (any("DEM_global_mosaic_hillshade" in u and "ColorHillshade" in u for u in reqs) or (srcs and all("ColorHillshade" in u for u in srcs))) and "Depth, feet" not in await pg.inner_text("#legend"))

        # extras: the chips and the Layers checkboxes stay in step
        await pg.click("#botOpts [data-opt=lHigh]"); await pg.wait_for_timeout(600)
        a = await pg.evaluate("({ chip: document.querySelector('#botOpts [data-opt=lHigh]').classList.contains('on'), box: document.querySelector('#lHigh').checked, s: JSON.parse(localStorage.getItem('sfc.state')).high })")
        check("chip_turns_layer_on", a["chip"] and a["box"] and a["s"] is True, a)
        await pg.evaluate("(() => { const c = document.querySelector('#lHigh'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(400)
        check("layers_turns_chip_off", not await pg.evaluate("document.querySelector('#botOpts [data-opt=lHigh]').classList.contains('on')"))
        await pg.click("#botOpts [data-opt=dBand]"); await pg.wait_for_timeout(600)
        check("highlight_chip", (await pg.evaluate(ST))["dBand"] is True and "ft" in await pg.inner_text("#legend"))
        await pg.click("#botOpts [data-opt=dBand]"); await pg.wait_for_timeout(400)

        # Temps: one-tap extras, and the source line folds
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
        t = await pg.evaluate("""() => ({ opts: [...document.querySelectorAll('#tempOpts button')].map(b => b.textContent + (b.classList.contains('on') ? '*' : '')), noteH: document.querySelector('#tbNote').offsetHeight,
            bar: document.querySelector('#dayBar').getBoundingClientRect().bottom, sheet: document.querySelector('#sheet').getBoundingClientRect().top })""")
        out["temps"] = t
        check("temps_extras", [o.rstrip("*") for o in t["opts"]][:2] == ["Breaks", "Degree lines"] and t["opts"][2].startswith("Highlight ") and "Breaks*" in t["opts"], t)
        check("temps_note_one_line", t["noteH"] <= 20 and t["bar"] <= t["sheet"], t)
        await pg.click("#tbNote"); await pg.wait_for_timeout(200)
        check("temps_note_opens", await pg.evaluate("document.querySelector('#tbNote').offsetHeight") > 20)
        await pg.click("#tempOpts [data-opt=lBreaks]"); await pg.wait_for_timeout(500)
        check("breaks_chip", (await pg.evaluate(ST))["breaks"] is False and not await pg.evaluate("document.querySelector('#lBreaks').checked"))
        await pg.click("#tempOpts [data-opt=lBreaks]"); await pg.wait_for_timeout(300)
        await pg.click("#tempOpts [data-opt=tBand]"); await pg.wait_for_timeout(600)
        check("highlight_temp_chip", (await pg.evaluate(ST))["tBand"] is True and "bright" in await pg.inner_text("#legend"), await pg.inner_text("#legend"))
        await pg.click("#ovPick [data-ov=chl]"); await pg.wait_for_timeout(600)
        check("no_extras_for_water_color", await pg.evaluate("document.querySelector('#tbOpts').hidden"))
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
