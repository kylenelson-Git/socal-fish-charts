"""Deploy gate (v0.18.4): the app as built must load with no script errors.
Serves web/ locally, blocks every request that leaves the machine (so NOAA or GitHub being slow can't fail a deploy),
and fails if the page throws or never says it's ready.   python3 tools/smoke.py [web dir]"""
import asyncio, sys, threading, http.server, functools, socketserver
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
WEB = sys.argv[1] if len(sys.argv) > 1 else 'web'
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=WEB)); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{port}/'
async def main():
    errs = []
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width': 390, 'height': 844})
        pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
        code = ('.js', '.css', '.html', '/')
        pg.on('response', lambda r: errs.append(f'{r.status} {r.url}') if r.url.startswith(BASE) and r.status >= 400 and r.url.split('?')[0].endswith(code) else None)
        pg.on('requestfailed', lambda r: errs.append(f'failed {r.url}') if r.url.startswith(BASE) and r.url.split('?')[0].endswith(code) and not r.url.endswith('sw.js') else None)
        await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.goto(BASE + 'index.html')
        try: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        except Exception: errs.append('never became ready in 60 s')
        # v0.29: a new phone opens Home and is asked its harbor once; then each section opens from its tile, and the SD mark goes Home
        try:
            await pg.click('#portList button', timeout=10000); await pg.wait_for_timeout(300)
            for t, tabs in (('plan', ('today', 'spots')), ('log', ('marks', 'log')), ('groups', ())):
                await pg.click(f'#tiles [data-go={t}]', timeout=10000); await pg.wait_for_timeout(300)
                if t == 'log' and await pg.query_selector('#hlog:not([hidden])'):   # v0.33.0: Log book is a page; its My spots tab opens Mine, which has the Log tab
                    await pg.click('#hlog [data-lt=spots]', timeout=10000); await pg.wait_for_timeout(300)
                    if await pg.query_selector('#hlogSpots:not([hidden]) [data-sa=more]'):   # v0.36.0: My spots is a page too; its Routes, tracks and more opens Mine
                        await pg.click('#hlogSpots [data-sa=more]', timeout=10000); await pg.wait_for_timeout(300)
                for tb in tabs:   # v0.31.0: Plan is a page with its own tabs (pages.js); a section in the panel has the panel's
                    onpage = await pg.query_selector(f'#hpage:not([hidden]) [data-pt={tb}]')
                    await pg.click(f'#hpage [data-pt={tb}]' if onpage else f'.tabs [data-tab={tb}]', timeout=10000); await pg.wait_for_timeout(300)
                home = '#hbar [data-bar=home]' if await pg.query_selector('#hgrp:not([hidden]), #hpage:not([hidden])') else '#brandHome'   # v0.36.8: the Groups page covers the header, and so does Plan's Spots (part 6, Dec 23); the bar goes home
                await pg.click(home, timeout=10000); await pg.wait_for_timeout(300)
            await pg.click('#mapTile', timeout=10000); await pg.wait_for_timeout(300); await pg.click('#btnLayers', timeout=10000); await pg.wait_for_timeout(300)
        except Exception as e: errs.append(f'Home and its sections: {str(e)[:160]}')
        await b.close()
    print('SMOKE PASS' if not errs else f'SMOKE FAIL {errs}'); sys.exit(1 if errs else 0)
asyncio.run(main())
