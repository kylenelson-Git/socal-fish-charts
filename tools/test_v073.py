"""v0.7.3: a clean Wind view
- Wind view shows the weather only: current arrows, spot dots, reefs, reserves, the depth band and fathom lines step aside
  (and come back in the other views); the bottom goes a quiet gray so the colors match the key
- the key in Wind view has only the scale (no depth band, reserve or current lines); folded, it keeps the color bar
- the crosshair box leads with the picked forecast (seas, wind, gusts or rain) and follows the slider, with the time when
  it's not "now"; depth, temperature and current follow in small type
- a long key stops above the crosshair box instead of covering it
- "Back to now" only shows when the slider has moved; zoom buttons clear the round buttons

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v073.py http://127.0.0.1:8796/
"""
import asyncio, json, re, sys
from pathlib import Path
from playwright.async_api import async_playwright
from target_species import enable_targets

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "contrast": 1.9, "chartOp": .5, "fm": True, "dBand": True, "dMin": 150, "dMax": 300, "preset": "yellowtail",
         "cross": True, "cur": "now", "spots": True, "mpa": True, "struct": True, "bait": True, "wxv": "seas", "legMini": False, "port": 0}

LAYERS = """() => ({
  cur: document.querySelectorAll('.leaflet-cur-pane canvas').length,
  spots: [...document.querySelectorAll('.leaflet-marks-pane path')].filter(p => p.getAttribute('fill') === '#ffb020').length,
  reefs: document.querySelectorAll('.stk').length,
  depth: document.querySelectorAll('.leaflet-depth-pane canvas').length,
  wind: document.querySelectorAll('.leaflet-wind-pane canvas').length,
  relief: document.querySelector('.leaflet-relief-pane').className,
  legend: document.querySelector('#legend').innerText,
  hud: document.querySelector('#hud').innerText,
})"""

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        chrome = Path("/usr/bin/google-chrome")
        b = await p.chromium.launch(executable_path=str(chrome) if chrome.is_file() else None, args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  timezone_id="America/Los_Angeles", color_scheme="dark")
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        await enable_targets(pg)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(1500)
        await pg.evaluate(VIEW % (32.85, -117.45, 10)); await pg.wait_for_timeout(3500)

        # Bottom view: the fishing layers are there
        bot = await pg.evaluate(LAYERS)
        out["bottom"] = {k: v for k, v in bot.items() if k not in ("legend", "hud")}
        check("bottom_has_fishing_layers", bot["cur"] > 0 and bot["reefs"] > 0 and bot["spots"] > 0 and bot["depth"] > 0 and "150–300 ft" in bot["legend"], out["bottom"])

        # Wind view: only the weather
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(2500)
        wx = await pg.evaluate(LAYERS)
        out["wind"] = wx
        check("wind_hides_fishing_layers", wx["cur"] == 0 and wx["spots"] == 0 and wx["reefs"] == 0 and wx["depth"] == 0 and wx["wind"] > 0, wx)
        check("wind_quiet_gray_bottom", " wx" in wx["relief"] and " gray" not in wx["relief"], wx["relief"])
        check("wind_key_scale_only", "Seas" in wx["legend"] and not re.search(r"\d+–\d+ ft", wx["legend"]) and "reserve" not in wx["legend"] and "Current" not in wx["legend"], wx["legend"])
        lines = wx["hud"].split("\n")
        check("hud_seas_period_direction", bool(re.search(r"ft seas at \d+ s from [NESW]{1,3}", lines[0])), lines[0])   # v0.8.2: WaveWatch III
        check("hud_leads_with_seas", re.sub(r" at \d+ s from [NESW]{1,3}( \(short and steep\))?$", "", lines[0]).endswith("ft seas") and lines[1].startswith("Wind ") and any("°F" in l for l in lines[2:]) and any(re.search(r"\bCurrent\b[^\d\n]*\d+(?:\.\d+)?\s+kn\b", line) for line in lines[2:]), lines)
        # The first tap picks Wind. Tapping the active view opens its switches.
        await pg.click("#modes [data-mode=wind]")
        await pg.click("#wxView [data-v=wind]")
        await pg.wait_for_selector("#wxView [data-v=wind].on")
        await pg.click("#optClose")
        await pg.wait_for_selector("#optPanel", state="hidden")
        h = (await pg.text_content("#hud")) or ""
        check("hud_follows_pick", " kn" in h.split("ft")[0] or h.startswith("Calm"), h)
        geo = await pg.evaluate("() => { const a = document.querySelector('#legend').getBoundingClientRect(), b = document.querySelector('#hud').getBoundingClientRect(); return { legendBottom: a.bottom, hudTop: b.top }; }")
        check("key_clear_of_box", geo["legendBottom"] <= geo["hudTop"], geo)

        # v0.7.8: color is written straight into each tile (no shared scratch canvas: Safari mixed tiles up), and runs on across tile edges
        src = (Path(__file__).resolve().parent.parent / 'web' / 'app.js').read_text(encoding='utf-8')
        # The minified build has the same names and calls without spaces.
        compact = re.sub(r'\s+', '', src)
        body = compact[compact.index('functionpaintWind(t,c){'):compact.index('constWindLayer=L.GridLayer.extend')]
        check("wind_paint_has_no_scratch_canvas", 'drawImage' not in body and 'putImageData(img,0,0)' in body and 'wxOff' not in src)
        seam = await pg.evaluate("""() => { const tiles = [...document.querySelectorAll('.leaflet-wind-pane canvas')].map(c => ({ c, r: c.getBoundingClientRect() })); let off = 0, pairs = 0, painted = 0;   // off: edge pixels that don't match the tile next door (a few will: an arrow or a number crossing the edge)
            for (const a of tiles) for (const b of tiles) { if (Math.abs(a.r.right - b.r.left) > 1 || Math.abs(a.r.top - b.r.top) > 1) continue;   // b sits just right of a
              const A = a.c.getContext('2d').getImageData(a.c.width - 1, 0, 1, a.c.height).data, B = b.c.getContext('2d').getImageData(0, 0, 1, b.c.height).data; pairs++;
              for (let i = 0; i < A.length; i += 4 * 7) { if (A[i + 3] < 150 || B[i + 3] < 150) continue; painted++; if (Math.max(Math.abs(A[i] - B[i]), Math.abs(A[i + 1] - B[i + 1]), Math.abs(A[i + 2] - B[i + 2])) > 12) off++; } }
            return { pairs, painted, off }; }""")
        out["seam"] = seam
        check("wind_tiles_seamless", seam["pairs"] > 0 and seam["painted"] > 50 and seam["off"] <= seam["painted"] * .08, seam)

        # slider: the box takes the time; "Back to now" appears only off "now"
        if await pg.get_attribute("#btnFc", "aria-expanded") != "true":
            await pg.click("#btnFc")
        await pg.wait_for_selector("#wxSlider")
        now_hidden = await pg.evaluate("document.querySelector('#wxNow').hidden")
        await pg.evaluate("() => { const s = document.querySelector('#wxSlider'); s.value = String(+s.value + 8); s.dispatchEvent(new Event('input', { bubbles: true })); }")
        await pg.wait_for_timeout(600)
        h2 = await pg.evaluate("document.querySelector('#hud').innerText.split('\\n')[1] || ''")
        lab = await pg.text_content("#wxLabel")
        check("hud_time_off_now", lab.split(" · ")[0] and h2.startswith(lab.split(" · ")[0] + ":"), (lab, h2))
        check("back_to_now_only_when_moved", now_hidden and await pg.is_visible("#wxNow"), now_hidden)
        await pg.click("#wxNow"); await pg.wait_for_timeout(500)
        check("back_to_now_hides", await pg.evaluate("document.querySelector('#wxNow').hidden"))

        # folded key keeps its color bar
        await pg.click("#legend"); await pg.wait_for_timeout(300)
        fold = await pg.evaluate("() => { const e = document.querySelector('#legend'); return { mini: e.classList.contains('mini'), bar: getComputedStyle(e.querySelector('.bar')).display !== 'none', tog: !!e.querySelector('.legtog') }; }")
        check("folded_key_keeps_bar", fold["mini"] and fold["bar"] and not fold["tog"], fold)
        await pg.click("#legend"); await pg.wait_for_timeout(300)

        # back to Bottom: everything returns
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(2500)
        back = await pg.evaluate(LAYERS)
        check("layers_come_back", back["cur"] > 0 and back["spots"] > 0 and " wx" not in back["relief"] and "150–300 ft" in back["legend"], {k: v for k, v in back.items() if k != "hud"})

        # Temps with a long key: it stops above the crosshair box
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
        await pg.evaluate("() => { const s = JSON.parse(localStorage.getItem('sfc.state')); return s; }")
        geo2 = await pg.evaluate("() => { const a = document.querySelector('#legend').getBoundingClientRect(), b = document.querySelector('#hud').getBoundingClientRect(); return { legendBottom: a.bottom, hudTop: b.top, legendLeft: a.left, legendRight: a.right, hudLeft: b.left }; }")
        check("long_key_clear_of_box", geo2["legendBottom"] <= geo2["hudTop"] or geo2["legendRight"] <= geo2["hudLeft"], geo2)

        # zoom buttons clear the round buttons
        # v0.9.7: phones have no zoom buttons (pinch); the view buttons clear the round buttons instead
        z = await pg.evaluate("""() => {
          const zoom = document.querySelector('.leaflet-control-zoom');
          const modes = document.querySelector('#modes').getBoundingClientRect();
          const tools = document.querySelector('#tools').getBoundingClientRect();
          return {zoomShown: getComputedStyle(zoom).display !== 'none',
            visible: !!(modes.width && modes.height && tools.width && tools.height),
            across: tools.left - modes.right, below: tools.top - modes.bottom};
        }""")
        # The tool rail can sit below the views. Keep more than 4 px of clearance.
        out["gaps"] = z
        check("zoom_clear_of_tools", not z["zoomShown"] and z["visible"] and max(z["across"], z["below"]) > 4, z)
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
