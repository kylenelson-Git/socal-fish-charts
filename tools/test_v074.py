"""v0.7.4: a button on the right for the current arrows, and buoy labels that don't stack
- #btnCur in the right-hand stack: one tap shows the current arrows, one tap hides them; lit while they're on
- it comes back as the kind last used (now or the 24-hour average picked in Layers)
- Wind view keeps its own switch: it opens clean even when the arrows are on elsewhere, the button lays them over the
  wind map, and the other views keep their own setting
- a buoy with a water-temperature tag shows its wind and seas label beside the tag, never on top of it
- the stack of round buttons stays above the tab bar on a tall phone, a small phone and a phone on its side

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v074.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "spots": True, "mpa": True, "bait": True, "wind": True, "buoys": True, "wxv": "wind", "legMini": False, "port": 0}
CUR = """() => ({ on: document.querySelector('#btnCur').classList.contains('on'), pressed: document.querySelector('#btnCur').getAttribute('aria-pressed'),
  tiles: document.querySelectorAll('.leaflet-cur-pane canvas').length, cur: JSON.parse(localStorage.getItem('sfc.state')).cur,
  wxCur: JSON.parse(localStorage.getItem('sfc.state')).wxCur, legend: document.querySelector('#legend').innerText, toast: document.querySelector('#toast').textContent })"""
SEED = "if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', %s); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }"

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def page(vp):
            ctx = await b.new_context(service_workers="block", viewport=vp, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            await ctx.add_init_script(SEED % json.dumps(json.dumps(STATE)))
            pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            await pg.wait_for_timeout(1500)
            return pg, errs
        pg, errs = await page({"width": 390, "height": 844})
        await pg.evaluate(VIEW % (32.9, -117.6, 9)); await pg.wait_for_timeout(2500)

        # the button: in the right-hand stack, off to start, one tap on, one tap off
        where = await pg.evaluate("() => { const b = document.querySelector('#btnCur'); return { inTools: !!b.closest('#tools'), label: b.getAttribute('aria-label'), size: [b.offsetWidth, b.offsetHeight] }; }")
        check("button_in_stack", where["inTools"] and where["size"][0] >= 38 and where["size"][1] >= 38 and "urrent" in where["label"], where)   # 40 px since v0.9.7
        s0 = await pg.evaluate(CUR)
        check("starts_off", not s0["on"] and s0["tiles"] == 0 and s0["pressed"] == "false", s0)
        await pg.click("#btnCur"); await pg.wait_for_timeout(1200)
        s1 = await pg.evaluate(CUR); out["on"] = {k: s1[k] for k in ("on", "tiles", "cur", "toast")}
        check("tap_on", s1["on"] and s1["tiles"] > 0 and s1["cur"] == "now" and s1["pressed"] == "true" and "Current now" in s1["legend"] and "on" in s1["toast"], s1)
        await pg.click("#btnCur"); await pg.wait_for_timeout(800)
        s2 = await pg.evaluate(CUR)
        check("tap_off", not s2["on"] and s2["tiles"] == 0 and s2["cur"] == "off" and "Current" not in s2["legend"] and "off" in s2["toast"], s2)

        # it comes back as the kind picked in Layers
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("document.querySelector('#curMode [data-cur=day]').click()"); await pg.wait_for_timeout(600)
        await pg.evaluate("document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(500)
        d1 = await pg.evaluate(CUR)
        await pg.click("#btnCur"); await pg.wait_for_timeout(600); await pg.click("#btnCur"); await pg.wait_for_timeout(900)
        d2 = await pg.evaluate(CUR)
        check("remembers_24h_average", d1["cur"] == "day" and d1["on"] and d2["cur"] == "day" and d2["on"] and "24 h avg" in d2["legend"], (d1["cur"], d2["cur"], d2["legend"]))

        # Wind view has its own switch
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(2000)
        w0 = await pg.evaluate(CUR)
        check("wind_opens_clean", not w0["on"] and w0["tiles"] == 0 and w0["cur"] == "day", w0)
        await pg.click("#btnCur"); await pg.wait_for_timeout(1200)
        w1 = await pg.evaluate(CUR)
        check("wind_tap_on", w1["on"] and w1["tiles"] > 0 and w1["wxCur"] is True and "colored" in w1["toast"], w1)
        await pg.click("#btnCur"); await pg.wait_for_timeout(800)
        w2 = await pg.evaluate(CUR)
        check("wind_tap_off_keeps_other_views", not w2["on"] and w2["tiles"] == 0 and w2["cur"] == "day", w2)
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(1500)
        g = await pg.evaluate(CUR)
        check("bottom_still_on", g["on"] and g["tiles"] > 0, g)

        # buoy labels: beside the temperature tag, never on top of it
        await pg.evaluate(VIEW % (33.2, -117.6, 10)); await pg.wait_for_timeout(3000)
        lab = await pg.evaluate("""() => { const R = e => e.getBoundingClientRect(), tags = [...document.querySelectorAll('.buoytag')].map(R), wx = [...document.querySelectorAll('.wxm')];
            const hit = (a, b) => !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
            return { tags: tags.length, wx: wx.length, side: wx.filter(e => e.classList.contains('side')).length, stacked: wx.filter(e => tags.some(t => hit(R(e), t) && Math.abs((R(e).left + R(e).right) / 2 - (t.left + t.right) / 2) < 12)).length }; }""")
        out["buoy_labels"] = lab
        check("buoy_labels_side_by_side", lab["tags"] > 0 and lab["side"] > 0 and lab["stacked"] == 0, lab)
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(1500)
        check("no_side_in_wind_view", await pg.evaluate("document.querySelectorAll('.wxm.side').length") == 0)
        check("no_errors", not errs, errs[:5])

        # the stack stays above the tab bar
        fit = {}
        for name, vp in (("tall", {"width": 390, "height": 844}), ("small", {"width": 375, "height": 667}), ("sideways", {"width": 844, "height": 390})):
            pg2, _ = await page(vp)
            fit[name] = await pg2.evaluate("() => { const t = document.querySelector('#tools').getBoundingClientRect(), s = document.querySelector('#sheet').getBoundingClientRect(), z = document.querySelector('.leaflet-control-zoom').getBoundingClientRect(); return { toolsBottom: t.bottom, sheetTop: s.top, toolsTop: t.top, zoomBottom: z.bottom, n: [...document.querySelectorAll('#tools button')].filter(b => !b.hidden).length }; }")
            await pg2.context.close()
        out["fit"] = fit
        check("stack_above_tab_bar", all(v["toolsBottom"] <= v["sheetTop"] and v["toolsTop"] >= v["zoomBottom"] and v["n"] == 8 for v in fit.values()), fit)
        await b.close()
    print(json.dumps(out, indent=1))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
