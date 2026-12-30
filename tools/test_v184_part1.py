"""v0.18.4, from the Dec 8 code review of app.js lines 1-2021:
- a build with no water-colour data still starts when the saved view is Water color
- a position a hair under a whole degree prints as "34° 00.000′", never "33° 60.000′"
- a spot named like a spreadsheet formula is exported to CSV as text
- when the reserve map fails to load, the tap readout says the spot isn't checked (not silence)
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part1.py http://127.0.0.1:8796/"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(setup):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:160]))
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await setup(pg)
            await pg.goto(BASE + "index.html#map"); return pg, errs
        # 1. no water-colour data + saved Water color view
        async def no_chl(pg):
            async def strip(route):
                r = await route.fetch(); d = await r.json(); d.pop('chl', None); await route.fulfill(response=r, body=json.dumps(d))
            await pg.route("**/data/app.json*", strip)
            await pg.add_init_script("localStorage.setItem('sfc.state', JSON.stringify({ mode: 'temps', ov: 'chl' }))")
        pg, errs = await page(no_chl)
        try: await pg.wait_for_selector("body[data-ready='1']", timeout=30000)
        except Exception: fails.append('no-chl build never became ready')
        if errs: fails.append(f'no-chl build threw: {errs[:2]}')
        # 2-4. the hook, a formula-named spot, and a reserve map that fails to load
        async def hook(pg):
            await pg.route("**/data/mpa.json*", lambda r: r.abort())
            await pg.add_init_script("""localStorage.setItem('sfc.test', '1');
                localStorage.setItem('sfc.marks', JSON.stringify([{ name: '=HYPERLINK("http://x","y")', lat: 32.7, lon: -117.2, type: 'pin', t: '2026-12-08T00:00:00Z' }]))""")
        pg, errs = await page(hook)
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        dm = await pg.evaluate("sfcT.dmStr ? sfcT.dmStr(33.99999999, 'N', 'S') : 'no hook'")
        if '60.000' in dm or not dm.startswith('34°'): fails.append(f'dmStr: {dm}')
        csv = await pg.evaluate("(async () => { const f = await sfcT.plotterFile('csv'); return typeof f === 'string' ? f : f && f.text ? (typeof f.text === 'function' ? await f.text() : f.text) : JSON.stringify(f); })()")
        if "'=HYPERLINK" not in csv: fails.append(f'csv: {csv[-120:]}')
        await pg.evaluate("(() => { sfcT.mapNow.setView([32.6, -117.4], 11, { animate: false }); sfcT.mapNow.fire('click', { latlng: L.latLng(32.6, -117.4), containerPoint: L.point(195, 400), layerPoint: L.point(195, 400), originalEvent: new MouseEvent('click') }); })()")
        await pg.wait_for_timeout(1500)
        note = await pg.evaluate("[...document.querySelectorAll('.mparow')].map(e => e.textContent).join(' | ')")
        if 'checked' not in note: fails.append(f'reserve note: {note[:100]!r}')
        if errs: fails.append(f'page errors: {errs[:2]}')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
asyncio.run(main())
