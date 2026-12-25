"""v0.18.4, from the Dec 8 code review of the last third of app.js:
- where a no-take reserve and a special closure overlap (Anacapa, Judith Rock), the tap readout names the no-take reserve
- when the storm file can't be read, Today says so (an empty list used to look like "no storm")
- after a failed first load, Refresh loads the data (it used to say "Up to date")
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part3.py http://127.0.0.1:8796/"""
import asyncio, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(setup=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
            if setup: await setup(pg)
            await pg.goto(BASE + "index.html#map"); return pg
        # 1 and 2
        async def no_storms(pg): await pg.route("**/data/storms.json*", lambda r: r.fulfill(status=500, body='no'))
        pg = await page(no_storms); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
        a = await pg.evaluate("(() => { const a = sfcT.mpaAtT && sfcT.mpaAtT(34.00547, -119.39481); return a ? { name: a.name, noTake: !!a.noTake } : null; })()")
        if not a or not a['noTake']: fails.append(f'Anacapa overlap reads as {a}')
        box = await pg.evaluate("document.querySelector('#alertBox').hidden ? '' : document.querySelector('#alertBox').textContent")
        if 'Storm' not in box: fails.append(f'no note that storms could not be checked: {box[:80]!r}')
        # 3. the first load fails, then Refresh
        n = {'app': 0}
        async def first_fails(pg):
            async def h(route):
                n['app'] += 1
                if n['app'] <= 2: await route.abort()   # (opening the app asks twice: once early, and once more when that got no answer)
                else: await route.continue_()
            await pg.route("**/data/app.json*", h)
        pg = await page(first_fails); await pg.wait_for_timeout(4000)
        if await pg.evaluate("document.body.dataset.ready === '1'"): fails.append('test setup: the first load did not fail')
        await pg.evaluate("document.querySelector('[data-refresh]').click()")
        try: await pg.wait_for_selector("body[data-ready='1']", timeout=30000)
        except Exception: fails.append('Refresh after a failed first load never loaded the data')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
asyncio.run(main())
