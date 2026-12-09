"""Deploy gate (v0.18.4): the app as built must load with no script errors.
Serves web/ locally, blocks every request that leaves the machine (so NOAA or GitHub being slow can't fail a deploy),
and fails if the page throws or never says it's ready.   python3 tools/smoke.py [web dir]"""
import asyncio, sys, threading, http.server, functools, socketserver
from playwright.async_api import async_playwright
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
        for t in ('today', 'marks', 'log'):
            el = await pg.query_selector(f'[data-tab={t}]')
            if el: await el.click(); await pg.wait_for_timeout(300)
        await b.close()
    print('SMOKE PASS' if not errs else f'SMOKE FAIL {errs}'); sys.exit(1 if errs else 0)
asyncio.run(main())
