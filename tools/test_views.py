import asyncio
from playwright.async_api import async_playwright
from target_species import enable_targets
URL = "http://127.0.0.1:8790/index.html#map"
VIEWS = [("gray_ptloma", "gray", None, 32.70, -117.275, 14), ("halibut_os", None, "halibut", 33.17, -117.39, 14), ("rock_box", None, "rockfish", 33.278, -117.575, 14), ("dark_ptloma", "dark", None, 32.70, -117.275, 14)]
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page(); fails = []
        pg.on("requestfailed", lambda r: fails.append(r.url[:90] + " " + (r.failure or "")))
        await enable_targets(pg)
        await pg.goto(URL); await pg.wait_for_selector("body[data-ready='1']", timeout=20000)
        for name, mode, preset, lat, lon, z in VIEWS:
            if preset: await pg.evaluate(f"document.querySelector('#presets [data-preset={preset}]').click()")
            elif mode == 'dark':
                await pg.evaluate("document.querySelector('#modes [data-mode=gray]').click()"); await pg.evaluate("document.querySelector('#tones [data-tone=gray]').click()")   # (Dark gray was removed in v0.15.3: Gray stands in)
            else: await pg.evaluate(f"document.querySelector('#modes [data-mode={mode}]').click()")
            await pg.evaluate(f"window.__map && 0")
            await pg.evaluate("""([lat,lon,z]) => { const m = document.querySelector('#map')._leaflet_map; }""", [lat, lon, z])
            # Leaflet map instance isn't global; drive it through the hash-free API: use keyboard-less approach via a test hook
            await pg.evaluate("([lat,lon,z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail:{lat,lon,z}}))", [lat, lon, z])
            await pg.wait_for_timeout(4000)
            await pg.screenshot(path=f"/home/claude/app/v_{name}.png")
        print("failed requests:", len(fails)); print("\n".join(fails[:8]))
        await b.close()
asyncio.run(run())
