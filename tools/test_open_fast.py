"""The app opens fast on a weak signal (Kyle, Dec 15 and 23, 2026: speed). Its own little servers can hold any file back, as a slow line does:
  - after the first paint the app's code is asked for all at once, with the day's chart beside it, once;
  - a chart saved on this phone under a day ago shows at once, the site's newest takes its place when it comes, and nothing says meanwhile that it couldn't be checked;
  - an older saved chart, or one that can't be drawn, never shows ahead of the site's answer;
  - a past day someone picked meanwhile stays; an answer that comes after a later one's isn't used;
  - the offline copy isn't fetched while the chart is still coming, and doesn't fetch again what the page just did.
    python3 tools/run_gate.py --only test_open_fast.py        (needs: cryptography)"""
import asyncio, contextlib, datetime as dt, gzip, hashlib, http.server, json, os, re, ssl, sys, tempfile, threading, time
from playwright.async_api import async_playwright
WEB = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('http') else 'web'
CHART = json.load(open(os.path.join(WEB, 'data/app.json')))
now = lambda h=0: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%MZ')
HOLD, SEEN, SWAP, OFF, HALF = {}, [], {}, set(), {}   # path: seconds to wait; (path, when, status, bytes); path: other content; paths with no answer at all; path: seconds between the first half of the file and the rest


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass
    def do_GET(self):
        p = self.path.split('?')[0].lstrip('/') or 'index.html'; f = os.path.join(WEB, p); at = time.time(); row = [p + (' (for the drawing worker)' if (self.headers.get('Referer') or '').endswith('depthwork.js') else ''), at, 0, 0]; SEEN.append(row)   # (depthwork.js, the background worker, loads depth.js and relief.js for itself)
        end = at + HOLD.get(p, 0)
        while time.time() < end and p in HOLD: time.sleep(.05)
        if p in OFF: self.close_connection = True; return self.connection.close()
        if p not in SWAP and not os.path.isfile(f): body, code = b'no', 404
        else: body, code = SWAP[p] if p in SWAP else open(f, 'rb').read(), 200
        tag = '"' + hashlib.md5(body).hexdigest() + '"'
        if code == 200 and self.headers.get('If-None-Match') == tag: code, body = 304, b''
        kind = {'html': 'text/html', 'js': 'text/javascript', 'css': 'text/css', 'json': 'application/json', 'webp': 'image/webp', 'png': 'image/png', 'svg': 'image/svg+xml', 'woff2': 'font/woff2', 'webmanifest': 'application/manifest+json'}.get(p.rsplit('.', 1)[-1], 'application/octet-stream')
        row[2], row[3] = code, len(body)
        try:
            self.send_response(code); self.send_header('Content-Type', kind); self.send_header('ETag', tag); self.send_header('Cache-Control', 'max-age=600')
            if code != 304: self.send_header('Content-Length', str(len(body)))
            self.end_headers(); half = len(body) // 2 if p in HALF else 0
            if half:
                self.wfile.write(body[:half]); self.wfile.flush(); end = time.time() + HALF[p]
                while time.time() < end and p in HALF: time.sleep(.05)
            self.wfile.write(body[half:])
        except OSError: pass


def serve(tls=False):
    class S(http.server.ThreadingHTTPServer):
        daemon_threads = True; request_queue_size = 128
        def handle_error(self, *a): pass
    s = S(('127.0.0.1', 0), H)
    if tls:   # the app sets up its offline copy only over https
        from cryptography import x509; from cryptography.hazmat.primitives import hashes, serialization as ser; from cryptography.hazmat.primitives.asymmetric import ec
        k = ec.generate_private_key(ec.SECP256R1()); n = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'localhost')]); t = dt.datetime.now(dt.timezone.utc)
        c = x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1).not_valid_before(t - dt.timedelta(days=2)).not_valid_after(t + dt.timedelta(days=2)).sign(k, hashes.SHA256())
        with tempfile.NamedTemporaryFile(suffix='.pem') as f:
            f.write(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()) + c.public_bytes(ser.Encoding.PEM)); f.flush()
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(f.name)
        s.socket = ctx.wrap_socket(s.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http{'s' if tls else ''}://127.0.0.1:{s.server_address[1]}/"


fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f'PASS {name}', flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)
def chart(built, plus=0, **more):   # the day's chart as built at another moment, its buoys warmer by plus so the two can be told apart
    c = json.loads(json.dumps(CHART)); c['built'] = built; c.update(more)
    for b in c['buoys']:
        if isinstance(b.get('f'), (int, float)): b['f'] = round(b['f'] + plus, 2)
    return json.dumps(c).encode()
def asked(p): return [r for r in SEEN if r[0] == p]
def reset(): HOLD.clear(); SEEN.clear(); SWAP.clear(); OFF.clear(); HALF.clear()
INIT = "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2, mode: 'temps', speed: 20 })); }"
SAY = "(() => ({ ready: document.body.dataset.ready === '1', built: window.sfcT && sfcT.D ? sfcT.D.built : null, words: document.body.innerText + ' ' + (document.querySelector('#headsBox') || {}).textContent + ' ' + (document.querySelector('#tbNote') || {}).textContent, stamp: (document.querySelector('#stamp') || {}).textContent, day: (document.querySelector('#dayLabel') || {}).textContent }))()"


@contextlib.asynccontextmanager
async def phones():   # the browser, the two servers and the steps every check uses (tools/test_open_swap.py too)
    http_, tls = serve(), serve(True)
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--ignore-certificate-errors'])
        async def ctx_(base, sw='allow', route=True):
            c = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', service_workers=sw, ignore_https_errors=True)
            await c.add_init_script(INIT)
            if route: await c.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())   # (this turns the browser's own cache off)
            return c
        async def phone(base, kept):   # a phone that has opened the app before, with this chart saved on it
            reset(); SWAP['data/app.json'] = kept; c = await ctx_(base); pg = await c.new_page(); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
            await pg.goto(base); await until(pg, ready)
            await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready).then(() => 1)"); await until(pg, '!!navigator.serviceWorker.controller')
            await pg.reload(); await until(pg, ready); await until(pg, "caches.match(new URL('data/app.json', document.baseURI).href, { cacheName: 'sfc-data' }).then(r => !!r)"); await asyncio.sleep(.5); SEEN.clear(); return c, pg
        yield http_, tls, ctx_, phone
        await b.close()
async def until(pg, js, sec=30):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        try:
            if await pg.evaluate(js): return True
        except Exception as e:
            if 'navigat' not in str(e) and 'destroyed' not in str(e): raise
        await asyncio.sleep(.05)
    return False
ready = "document.body && document.body.dataset.ready === '1'"
built = lambda t: f"!!window.sfcT && !!sfcT.D && sfcT.D.built === '{t}'"
def done(): print(f'{passes} passed, {len(fails)} failed'); sys.exit(1 if fails else 0)


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        # 1. a first visit: the code all at once after the first paint, and the chart beside it
        tags = re.findall(r'<script src="([^"]+)"', open(os.path.join(WEB, 'index.html')).read()); boot = open(os.path.join(WEB, 'boot.js')).read(); m = re.search(r'\bCODE\s*=\s*\[([^\]]*)\]', boot)
        code = re.findall(r'''["']([^"']+)["']''', m.group(1)) if m else []
        check('1a boot.js names every script of the page, in order', code == [t for t in tags if t != 'boot.js'], [code, tags])
        reset(); HOLD.update({'app.css': .8, 'home.js': 2.5, 'app.js': 4}); c = await ctx_(http_, 'block'); pg = await c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200])); t0 = time.time()
        await pg.goto(http_, wait_until='commit'); await asyncio.sleep(2)
        early = {r[0] for r in SEEN}; check('1b every script is asked for before the first slow one has arrived', set(tags) <= early, sorted(set(tags) - early))
        check('1c so is the day’s chart', 'data/app.json' in early, sorted(early))
        check('1c2 public harbors requested alongside the chart', 'data/spots.json' in early, sorted(early))
        late = await pg.evaluate("(() => { const p = performance.getEntriesByName('first-contentful-paint')[0], r = performance.getEntriesByType('resource').find(e => /app\\.js/.test(e.name)); return p && r ? Math.round(r.startTime - p.startTime) : null; })()")
        check('1d after the first paint, not ahead of it', late is not None and late > -300, late)   # (the styles come 0.8 s in, so asking ahead of the paint is far below this; the paint's own time is noted up to a few frames late on a busy computer)
        await until(pg, ready); await asyncio.sleep(.5)
        check('1e each is asked for once', all(len(asked(f)) == 1 for f in [*tags, 'data/app.json']), {f: len(asked(f)) for f in [*tags, 'data/app.json'] if len(asked(f)) != 1})
        check('1e2 one public harbor request', len(asked('data/spots.json')) == 1, len(asked('data/spots.json')))
        check('1f and the app opens with no error', not errs and (await pg.evaluate(SAY))['built'] == CHART['built'], errs); await c.close()
        # the first answer lost: asked once more before anything says the data didn't load
        reset(); OFF.add('data/app.json'); c = await ctx_(http_, 'block'); pg = await c.new_page(); HOLD['app.js'] = 2; await pg.goto(http_, wait_until='commit'); await until(pg, '!!window.sfcChart', 5); await asyncio.sleep(1); OFF.clear()
        check('1g a chart whose first try got no answer is asked for again', await until(pg, ready, 15) and (await pg.evaluate(SAY))['built'] == CHART['built'], [r[:1] + r[2:] for r in asked('data/app.json')]); await c.close()

        # 2. a chart saved under a day ago: at once, then the site's
        old, new = now(3), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new, 1); HOLD['data/app.json'] = 6; t0 = time.monotonic()
        await pg.goto(http_, wait_until='commit'); up = await until(pg, ready, 5); took = round(time.monotonic() - t0, 1); s = await pg.evaluate(SAY)
        check('2a the saved chart shows while the site is still being asked', up and s['built'] == old, [took, s['built']])
        check('2b nothing says it couldn’t be checked, and nothing is called old for it', not re.search(r'couldn.t check|Update with a signal|Couldn.t load|offline', s['words'] + (s['stamp'] or '')) and up, s['stamp'])
        check('2c the site’s newest takes its place when it comes', await until(pg, built(new), 12), (await pg.evaluate(SAY))['built'])
        f = await pg.evaluate('[sfcT.D.buoys.map(b => b.f)]'); check('2d with its own readings', f[0] == [x.get('f') for x in json.loads(SWAP['data/app.json'])['buoys']], f)
        check('2e the chart was asked for once', len(asked('data/app.json')) == 1, len(asked('data/app.json'))); check('2f no error', not pg.errs, pg.errs)
        # the site gives no answer: the saved one stays
        await asyncio.sleep(.5); OFF.add('data/app.json'); HOLD.clear(); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 15); await asyncio.sleep(1.5); s = await pg.evaluate(SAY)
        check('2g with no answer the saved chart stays, and nothing says today’s data didn’t load', s['ready'] and s['built'] == new and 'Couldn’t load' not in s['words'], s['built']); await c.close()

        # 3. saved more than a day ago: the site's answer first, as before
        old, new = now(30), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new); HOLD['data/app.json'] = 4; await pg.goto(http_, wait_until='commit'); await asyncio.sleep(2.5); s = await pg.evaluate(SAY)
        check('3a a chart over a day old doesn’t show ahead of the site’s answer', not s['ready'] and s['built'] is None, s['built']); check('3b which then shows', await until(pg, ready) and (await pg.evaluate(SAY))['built'] == new); await c.close()

        # 4. a saved chart that can't be drawn gives way to the site's
        old, new = now(3), now(0.2); c, pg = await phone(http_, chart(old)); bad = json.loads(chart(old)); bad['temp15'] = bad['temp'] = None; SWAP['data/app.json'] = chart(new)
        await pg.evaluate("async t => { const k = await caches.open('sfc-data'), u = new URL('data/app.json', document.baseURI).href; await k.put(u, new Response(t, { headers: { 'Content-Type': 'application/json' } })); }", json.dumps(bad))
        HOLD['data/app.json'] = 2; await pg.goto(http_, wait_until='commit'); ok = await until(pg, ready, 12); s = await pg.evaluate(SAY); check('4a a saved chart that can’t be drawn gives way to the site’s', ok and s['built'] == new and 'Couldn’t load' not in s['words'], s['built']); await c.close()

        # 5. a past day picked while the answer is on its way
        old, new = now(3), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new); HOLD['data/app.json'] = 5; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 5)
        await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await pg.evaluate('sfcT.layers.day(2)'); d = (await pg.evaluate(SAY))['day']; await asyncio.sleep(6.5); s = await pg.evaluate(SAY)
        check('5a a past day picked meanwhile stays', bool(d) and s['day'] == d and s['built'] == old, [d, s['day'], s['built']]); await pg.evaluate('sfcT.layers.day(null)')
        check('5b back on the latest, the site’s chart takes its place', await until(pg, built(new), 6), (await pg.evaluate(SAY))['built']); await c.close()

        # 6. the first answer comes after a later one's
        old, mid, new = now(5), now(2), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(mid)
        await c.add_init_script("{ const f = window.fetch; let n = 0; window.fetch = function (u, ...a) { const r = f.call(this, u, ...a); return String(u).includes('data/app.json') && !n++ ? r.then(x => new Promise(ok => { window.__late = () => ok(x); })) : r; }; }")
        await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await asyncio.sleep(1); SWAP['data/app.json'] = chart(new); await pg.evaluate("void document.querySelector('[data-refresh]').click()"); got = await until(pg, built(new), 15)
        await pg.evaluate('window.__late && __late()'); await asyncio.sleep(1.5); s = await pg.evaluate(SAY); check('6a a late first answer doesn’t take the place of a newer one', got and s['built'] == new and await pg.evaluate('!!window.__late'), [got, s['built'], new]); await c.close()

        # 7. the offline copy (the app itself sets it up, over https)
        reset(); HOLD['data/app.json'] = 7; c = await ctx_(tls); pg = await c.new_page(); await pg.goto(tls, wait_until='commit'); await asyncio.sleep(5.5)
        check('7a isn’t fetched while a first visit’s chart is still coming', not asked('sw.js') and not (await pg.evaluate(SAY))['ready'], [r[0] for r in asked('sw.js')]); await until(pg, ready, 15)
        check('7b and is once it’s in', await until(pg, 'navigator.serviceWorker.getRegistration().then(r => !!(r && r.active))', 25)); await c.close()
        # a chart that never comes: 15 seconds at the most is the rule in app.js (tools/test_open_swap.py); ↻ Refresh doesn't wait
        reset(); OFF.add('data/app.json'); c = await ctx_(tls); pg = await c.new_page(); await pg.goto(tls, wait_until='commit')
        check('7c with no chart at all it’s still set up', await until(pg, 'navigator.serviceWorker.getRegistration().then(r => !!r)', 30)); await c.close()
        # nothing the page has just fetched is sent again (over http, where the browser keeps files)
        reset(); c = await ctx_(http_, route=False); pg = await c.new_page(); cdp = await c.new_cdp_session(pg); await cdp.send('Network.enable'); await cdp.send('Network.setBlockedURLs', {'urls': ['*.gov/*', '*.com/*', '*.dev/*']})
        await pg.goto(http_); await until(pg, ready); await asyncio.sleep(1); n = len(SEEN)
        await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready).then(() => 1)"); again = [r for r in SEEN[n:] if r[0] in ('app.js', 'data/app.json', 'app.css', 'home.css', 'vendor/leaflet.js')]
        check('7d the offline copy asks about each file but doesn’t fetch again what the page just did', len(again) == 5 and all(r[2] == 304 for r in again), [r[:1] + r[2:] for r in again])
        whole = await pg.evaluate("caches.keys().then(async ks => { const k = await caches.open(ks.find(x => x.startsWith('sfc-shell'))), r = await k.match('app.js'); return r ? (await r.text()).length : 0; })"); check('7e and holds them whole', whole > 500000, whole); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
