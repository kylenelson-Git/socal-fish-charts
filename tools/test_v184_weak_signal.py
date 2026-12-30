"""v0.18.4: on a weak signal the website doesn't hang. When the data server accepts a request and then never answers, the
service worker gives up after 9 seconds and serves the last saved copy (marked as saved), like the iPhone app does.
Runs its own little server so it can stall the data files:   python3 tools/test_v184_weak_signal.py [web dir]"""
import asyncio, sys, time, re, threading, http.server, functools
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
WEB = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('http') else 'web'
STALL = {'on': False}
DATA = re.compile(r'/data/(app|currents|curfc|pastcur|now|history|wind|bait|landings|kelp|baja|storms|daypass)\.json')
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if STALL['on'] and DATA.search(self.path): time.sleep(120); return   # accepted, never answered: a dead-slow link
        super().do_GET()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=WEB)); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_address[1]}/'
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.goto(BASE + 'index.html#map'); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready).then(() => 1)"); await pg.wait_for_timeout(1500)   # (the app registers it only on https)
        await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)   # now controlled: the data is saved
        if not await pg.evaluate('!!navigator.serviceWorker.controller'): fails.append('the worker never took control')
        STALL['on'] = True
        t0 = time.time(); await pg.goto(BASE + 'index.html#map')
        try: await pg.wait_for_selector("body[data-ready='1']", timeout=40000)
        except Exception: fails.append('still waiting after 40 s with the data server stalled')
        took = time.time() - t0
        marked = await pg.evaluate("fetch('data/app.json').then(r => r.headers.get('X-SFC-Saved'))") if not fails else None
        if not fails and marked is None: fails.append('the saved copy is not marked as saved')
        print(f'ready in {took:.0f} s; saved-copy mark: {marked!r}')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
asyncio.run(main())
