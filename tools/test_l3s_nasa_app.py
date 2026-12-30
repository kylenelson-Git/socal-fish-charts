"""The app when the sharp map came from NASA's archive (pipeline/l3s_nasa.py, Dec 22, 2026): the map's credit and the Heads up line
say so, on a 320-pixel phone, and neither shows on a normal chart.
    python3 -m http.server 8796 -d web &  python3 tools/test_l3s_nasa_app.py [BASE]"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'data-2026-12-11', 'app.json')
OUT = os.environ.get('NASA_SHOTS', '/tmp/nasa-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
VIA = 'NOAA/STAR ACSPO via NASA PO.DAAC'
HEAD = 'NOAA’s server isn’t delivering its newest sharp temperature map, so this chart uses NASA’s copy of the same map (newest day Thu Dec 10).'
fails = []
def check(name, ok, got=None):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f': {json.dumps(got, default=str, ensure_ascii=False)[:500]}'), flush=True); fails.extend([] if ok else [name])
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for tag, w, via in (('normal', 390, False), ('nasa', 390, True), ('nasa320', 320, True)):
            ctx = await b.new_context(viewport={'width': w, 'height': 780}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            d = json.load(open(DATA)); d['heads'] = [HEAD] if via else []; d['asof'] = d['built']
            if via: d['sharpVia'] = VIA
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await pg.route('**/sw.js', lambda r: r.abort())
            body = json.dumps(d)
            async def served(r): await r.fulfill(status=200, content_type='application/json', body=body)
            await pg.route('**/data/app.json', served)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2 })); localStorage.setItem('sfc.portSet', '1')")
            await pg.goto(BASE + 'index.html#map'); await pg.wait_for_selector("body[data-ready='1']", timeout=30000); await pg.wait_for_timeout(800)
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(800)
            txt = await pg.evaluate("document.querySelector('.leaflet-control-attribution').textContent"); heads = await pg.evaluate("document.querySelector('#headsBox').textContent")
            check(f'{tag}: the credit {"names NASA’s copy once" if via else "is as before"}', txt.count(VIA) == (1 if via else 0) and txt.count('Water:') == 1, txt)
            check(f'{tag}: the Heads up line', (HEAD in heads) == via, heads)
            await pg.wait_for_timeout(1500); await pg.evaluate("document.querySelector('#tbNote').click()") if via else None; await pg.wait_for_timeout(300)
            await pg.screenshot(path=f'{OUT}/{tag}.png')
            if via:
                await pg.evaluate("(document.querySelector('.leaflet-control-attribution')).scrollIntoView()")
                r = await pg.evaluate("(() => { const e = document.querySelector('.leaflet-control-attribution'), r = e.getBoundingClientRect(), s = getComputedStyle(e); return {l: r.left, r: r.right, t: r.top, b: r.bottom, fs: parseFloat(s.fontSize), clip: e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1, vis: s.visibility + s.display + s.opacity} })()"); print('     credit', r)
            check(f'{tag}: no page errors', not errs, errs); await ctx.close()
        await b.close()
    print('ALL PASS' if not fails else f'FAILED: {fails}'); sys.exit(1 if fails else 0)
asyncio.run(main())
