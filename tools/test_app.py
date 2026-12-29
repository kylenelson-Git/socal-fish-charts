import asyncio, sys, json
from playwright.async_api import async_playwright
from target_species import enable_targets
URL = "http://127.0.0.1:8790/index.html#map"
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        out = {}
        for name, vp, mobile in (("m", {"width": 390, "height": 844}, True), ("d", {"width": 1280, "height": 860}, False)):
            ctx = await b.new_context(service_workers="block", viewport=vp, device_scale_factor=2, is_mobile=mobile, has_touch=mobile)
            pg = await ctx.new_page(); errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
            pg.on("console", lambda m: errs.append(m.type + " " + m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
            await enable_targets(pg)
            await pg.goto(URL); await pg.wait_for_selector("body[data-ready='1']", timeout=20000)
            await pg.wait_for_timeout(1200)
            await pg.screenshot(path=f"/home/claude/app/shot_{name}_gray.png")
            # temps mode via overlay chip
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
            await pg.screenshot(path=f"/home/claude/app/shot_{name}_temps.png")
            leg = await pg.inner_text("#legend")
            # tap the map near Box Canyon-ish
            box = await pg.query_selector("#map"); bb = await box.bounding_box()
            await pg.mouse.click(bb["x"] + bb["width"] * 0.62, bb["y"] + bb["height"] * 0.42); await pg.wait_for_timeout(800)
            ro = await pg.inner_text("#readout") if await pg.is_visible("#readout") else "NO READOUT"
            await pg.screenshot(path=f"/home/claude/app/shot_{name}_tap.png")
            # mark it
            await pg.click("#markIt"); await pg.wait_for_timeout(300)
            nmarks = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks')||'[]').length")
            # presets
            await pg.evaluate("document.querySelector('#presets [data-preset=rockfish]').click()"); await pg.wait_for_timeout(500)
            tip = await pg.inner_text("#tip")
            await pg.evaluate("document.querySelector('.tabs [data-tab=spots]').click()"); await pg.wait_for_timeout(300)
            nspots = await pg.evaluate("document.querySelectorAll('#spotList li').length")
            await pg.screenshot(path=f"/home/claude/app/shot_{name}_spots.png")
            await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300)
            today = (await pg.inner_text("#p-today"))[:400]
            await pg.screenshot(path=f"/home/claude/app/shot_{name}_today.png")
            stamp = await pg.inner_text("#stamp")
            out[name] = {"errors": errs, "legend": leg, "readout": ro, "marks": nmarks, "tip": tip, "spots": nspots, "stamp": stamp, "today": today}
            await ctx.close()
        await b.close()
        print(json.dumps(out, indent=1, ensure_ascii=False))
asyncio.run(run())
