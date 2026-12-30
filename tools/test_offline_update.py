"""Weak signal, updates and the copy on the phone (requirements O1, O2, O4 and O7): the app's files come as one set or not at all, today's data counts once
all of it is here, and one visit is enough to open with no signal. The real service worker runs against this file's own little server, which plays two releases
of the app and a signal that drops, stalls, crawls or answers with a login page.
    python3 tools/run_gate.py --only test_offline_update.py   (or: python3 tools/test_offline_update.py [web dir])"""
import asyncio, http.server, json, mimetypes, os, re, sys, threading, time, urllib.parse
from playwright.async_api import async_playwright
WEB = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('http') else 'web'
ONLY = sys.argv[2:]   # (parts to run, while working on it)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:600] if info is not None else ''}", flush=True)
read = lambda f: open(os.path.join(WEB, f), encoding='utf-8').read()
CODE = ['index.html', 'app.css', 'app.js', 'depth.js', 'relief.js', 'drift.js', 'depthwork.js', 'native.js', 'vendor/leaflet.js', 'vendor/leaflet.css', 'boot.js', 'home.js', 'pages.js', 'logpage.js', 'home.css', 'logpage.css', 'friends.js', 'friends.css', 'fish.js', 'fish.css', 'terms.html', 'privacy.html']


def release(f, n):
    """One of the app's files as release n would have it: its own numbers, and a mark that says which release it is from."""
    t = read(f)
    if f == 'sw.js': t = re.sub(r'^const SUMS = \{.*\};$', 'const SUMS = {};', t, flags=re.M)   # (the packed code can carry the real files' checksums; these files are marked)
    if f == 'sw.js': t = SEEN + t   # (for open_)
    if f == 'sw.js': return re.sub(r"const APP = '[\d.]+'", f"const APP = '0.{n}.0'", re.sub(r'sfc-shell-v\d+', f'sfc-shell-v{n}', t)).replace('CALM = 8000', 'CALM = 1500').encode()   # (the check that waits for a quiet moment waits less here)
    if f == 'app.js':   # (the app registers its worker only over https; this server has none)
        t, a = re.subn(r"""(\bVERSION ?= ?["'])[\d.]+""", rf'\g<1>0.{n}.0', t, count=1); t, b = re.subn(r"""location\.protocol ?=== ?["']https:["']""", 'true', t); assert a and b, (a, b)
    return (t + (f'<!--REL:{n}-->' if f.endswith('.html') else f'\n/*REL:{n}*/')).encode()


SEEN = "self.addEventListener('fetch', e => { if (e.request.mode === 'navigate') setTimeout(() => fetch('still-here').catch(() => {}), 1000); });\n"   # a worker that was asked for the page, and is alive a second later


class Site:
    def __init__(s):
        s.n = 900; s.age = 0; s.rule = lambda p: None; s.log = []; s.alive = 0; s.files = {}; s.stop = False
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            def log_message(h, *a): pass
            def do_HEAD(h): h.do_GET()
            def do_GET(h):
                try: s.answer(h)
                except OSError: h.close_connection = True
        class S(http.server.ThreadingHTTPServer):
            request_queue_size = 256; daemon_threads = True
            def handle_error(h, *a): pass
        s.srv = S(('127.0.0.1', 0), H); threading.Thread(target=s.srv.serve_forever, daemon=True).start(); s.base = f'http://127.0.0.1:{s.srv.server_address[1]}/'
    def body(s, p, n):
        if p in CODE or p == 'sw.js':
            if (p, n) not in s.files: s.files[p, n] = release(p, n)
            return s.files[p, n]
        f = os.path.join(WEB, p); return open(f, 'rb').read() if os.path.isfile(f) else None
    def answer(s, h):
        p = urllib.parse.unquote(urllib.parse.urlsplit(h.path).path).lstrip('/') or 'index.html'
        if p == 'still-here': s.alive += 1; h.send_response(204); h.end_headers(); return   # (see SEEN)
        m = s.rule(p); s.log.append(p if h.command == 'GET' else 'HEAD ' + p)
        if m == 'down': h.close_connection = True; h.connection.close(); return
        b, ct = s.body(p, m if isinstance(m, int) else s.n), 'text/javascript' if p.endswith('.js') else mimetypes.guess_type(p)[0] or 'application/octet-stream'
        code = 200 if b is not None else 404
        if m == 'login': code, b, ct = 200, b'<!DOCTYPE html><html><body><h1>Harbor WiFi</h1><form>Log in</form></body></html>', 'text/html'
        if m == 'cut': b = b[:len(b) // 2]   # cut short, with a length that fits
        if callable(m): b = m(b)
        b = b or b''; tag = f'"{hash(b)}"'
        if code == 200 and not m and h.headers.get('If-None-Match') == tag: code, b = 304, b''
        h.send_response(code); h.send_header('Content-Type', ct); h.send_header('Cache-Control', f'max-age={s.age}'); h.send_header('ETag', tag)
        if code != 304: h.send_header('Content-Length', str(len(b)))
        h.end_headers()
        if h.command == 'HEAD': return
        if m in ('half', 'stall'):   # half: the connection breaks in the middle. stall: it stays open and nothing more comes
            h.wfile.write(b[:len(b) // 2]); h.wfile.flush()
            while m == 'stall' and not s.stop and s.rule(p) == 'stall': time.sleep(.1)
            h.close_connection = True; h.connection.shutdown(2); return
        if m == 'crawl':   # all of it, in 13 seconds, a little at a time
            step = len(b) // 26 + 1
            for i in range(0, len(b), step): h.wfile.write(b[i:i + step]); h.wfile.flush(); time.sleep(.5)
            return
        h.wfile.write(b)


PIC = 'icons/ui/alerts-48.webp'
CTRL = "!!(navigator.serviceWorker && navigator.serviceWorker.controller)"
READY = "document.body && document.body.dataset.ready === '1'"
MARKS = """async fs => { const o = {}; await Promise.all(fs.map(async f => { try { const m = /REL:(\\d+)/.exec(await (await fetch(f)).text()); o[f] = m ? +m[1] : 0; } catch (e) { o[f] = 'none'; } })); return o; }"""
CACHES = "(async () => { const o = {}; for (const k of await caches.keys()) if (k.startsWith('sfc-shell')) { const c = await caches.open(k), m = await c.match('sfc-set.json'); o[k] = m ? await m.json() : null; } return o; })()"
AGE = "(async () => { for (const k of await caches.keys()) if (k.startsWith('sfc-shell')) { const c = await caches.open(k), m = await c.match('sfc-set.json'); if (m) { const j = await m.json(); j.at -= 16 * 60000; await c.put(new URL('sfc-set.json', location.href).href, new Response(JSON.stringify(j))); } } })()"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1'])

        async def until(pg, js, s=20):
            end = time.time() + s
            while time.time() < end:
                try:
                    if await asyncio.wait_for(pg.evaluate(js), max(1, end - time.time())): return True   # (a page that never opened answers nothing at all)
                except Exception: pass   # (a reload in between)
                await asyncio.sleep(.15)
            return False
        async def phone():
            s = Site(); ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', JSON.stringify({ port: 0 })); } catch (e) {}")
            return s, ctx
        # Chrome can lose an opening that comes in the second between a new worker's skipWaiting() and its takeover: it starts the old worker again, asks it for the page and stops it some
        # 20 ms later, before it can answer. Nobody else is asked, and the page stays empty for good (seen step by step Dec 28, 2026: 1 in 8 when aimed at that second, about 1 in 100 here).
        # Only that is opened once more. A worker that was asked, is still there a second later and hasn't answered is the app's fault, and fails.
        async def open_(s, ctx, ready=20, again=True, marks=None):
            pg = await ctx.new_page()
            if marks is not None: marks.append(('new page', time.time()))
            pg.errs = []; pg.navs = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200])); pg.on('domcontentloaded', lambda f: pg.navs.append(1))
            was = s.alive
            try:
                await pg.goto(s.base, wait_until='commit', timeout=15000)
                if marks is not None: marks.append(('navigation commit', time.time()))
            except Exception as e:
                if marks is not None: marks.append(('navigation error', time.time()))
                pg.errs.append(str(e)[:100])
                if again and 'Timeout' in str(e) and was == s.alive:
                    print("NOTE the test's browser lost an opening: it stopped the worker it had just asked for the page. Opened again.", flush=True)
                    await asyncio.wait_for(pg.close(), 20)
                    if marks is not None: marks.append(('close before retry', time.time()))
                    return await open_(s, ctx, ready, False, marks)
            pg.up = await until(pg, READY, ready) if ready else None
            return pg
        async def used():   # a phone that has opened release 900 and has it whole
            s, ctx = await phone(); pg = await open_(s, ctx); assert await until(pg, CTRL, 40), 'the worker never took over'
            await pg.wait_for_timeout(1200); await pg.close(); pg = await open_(s, ctx); await pg.wait_for_timeout(1500); await pg.close(); return s, ctx
        down = lambda p: 'down'
        async def offline(s, ctx):   # opens with no signal: is the app up, and which release is each file from
            s.rule = down; pg = await open_(s, ctx, 12); m = await pg.evaluate(MARKS, CODE); r = [pg.up, sorted({str(v) for v in m.values()}), {f: v for f, v in m.items() if v != m['app.js']}, pg.errs[:2]]
            await pg.close(); return r
        one = lambda r, n: r[0] and r[1] == [str(n)]
        async def end(s, ctx): s.stop = True; await ctx.close(); s.srv.shutdown()
        parts = {}

        async def page():   # O1: only the app's own page is answered with a login page (a phone of its own: files gathered by an earlier try would hide it)
            s, ctx = await used(); s.n = 901; s.rule = lambda p: 'login' if p == 'index.html' else None; pg = await open_(s, ctx, 12); await pg.wait_for_timeout(9000); await pg.close(); r = await offline(s, ctx)
            check("o1_nor_the_apps_own_page_when_only_that_one_is_answered_so", one(r, 900), r)
            s.rule = lambda p: None; pg = await open_(s, ctx); await pg.wait_for_timeout(9000); await pg.close(); r = await offline(s, ctx); check("o1_and_the_next_good_signal_brings_the_release", one(r, 901), r); await end(s, ctx)

        async def update():   # O1, O7: an update on a signal that drops, then one that gets through
            s, ctx = await used(); s.n = 901; was = s.body; s.body = lambda p, n: was(p, n) + (b'\0' if p == PIC and n == 901 else b''); s.rule = lambda p: 'stall' if p == 'app.js' else None   # (release 901 changes a picture too)
            pg = await open_(s, ctx, 12); await pg.wait_for_timeout(9000); await pg.close(); r = await offline(s, ctx)
            check("o1_weak_signal_after_an_update_leaves_one_release_that_opens_with_no_signal", one(r, 900), r)
            s.rule = lambda p: 'login'; pg = await open_(s, ctx, 12); await pg.wait_for_timeout(2500); await pg.close(); r = await offline(s, ctx)
            check("o1_a_login_page_never_replaces_an_app_file", one(r, 900), r)
            s.rule = lambda p: 900 if p == 'app.js' else None; pg = await open_(s, ctx); await pg.wait_for_timeout(9000); await pg.close(); r = await offline(s, ctx)
            check("o7_an_old_app_js_handed_out_with_a_new_release_is_not_installed", one(r, 900), r)
            s.rule = lambda p: 'half' if p == 'home.css' else None; pg = await open_(s, ctx); await pg.wait_for_timeout(9000); c = await pg.evaluate(CACHES); await pg.close(); r = await offline(s, ctx)
            check("o7_an_install_cut_short_is_never_in_use_and_the_release_before_stays_whole", one(r, 900) and [k for k in c if c[k]] == ['sfc-shell-v900'], [r, c])
            s.rule = lambda p: 'login' if p == 'home.css' else None; pg = await open_(s, ctx); await pg.wait_for_timeout(8000); await pg.close(); r = await offline(s, ctx)
            check("o7_an_install_with_a_wrong_answer_is_dropped", one(r, 900), r)
            s.rule = lambda p: None; s.log.clear(); pg = await open_(s, ctx); t = await until(pg, "fetch('app.js').then(r => r.text()).then(t => t.includes('REL:901'))", 25); await pg.wait_for_timeout(1500); up = await until(pg, READY); await pg.wait_for_timeout(800); n = len(pg.navs); how = await pg.evaluate("performance.getEntriesByType('navigation')[0].type"); asked = s.log.count('app.js'); size = len(was(PIC, 901)); pic = await pg.evaluate("p => fetch(p).then(r => r.arrayBuffer()).then(b => b.byteLength)", PIC); await pg.close(); r = await offline(s, ctx)
            check("o1_one_opening_with_signal_brings_the_new_release_whole_with_one_reload", t and up and n in (1, 2) and how == 'reload' and one(r, 901), [t, up, n, how, r])   # (1: the new version took over before the first page had all its files, so boot.js opened it again)
            check("o1_what_had_arrived_before_is_not_downloaded_again", asked == 0, asked); check("o1_a_changed_picture_comes_with_its_release", pic == size + 1, [pic, size])
            s.n = 900; s.rule = lambda p: None; pg = await open_(s, ctx); t = await until(pg, "fetch('app.js').then(r => r.text()).then(t => t.includes('REL:900'))", 25); await pg.wait_for_timeout(1500); await pg.close(); r = await offline(s, ctx)
            check("o1_going_back_to_the_release_before_works_the_same_way", t and one(r, 900), [t, r]); await end(s, ctx)
        parts['update'] = update; parts['page'] = page

        async def repair():   # O7: a file that was still the old one at the install, one app.js's own number can't show
            s, ctx = await phone(); s.rule = lambda p: 899 if p in ('home.js', 'index.html') else None
            pg = await open_(s, ctx); await until(pg, CTRL, 40); await pg.wait_for_timeout(1000)
            m = await pg.evaluate(MARKS, CODE); await pg.close(); check("(the_phone_starts_with_two_old_files)", sorted({*m.values()}) == [899, 900], m)
            s.rule = lambda p: 'half' if p == 'logpage.js' else None; pg = await open_(s, ctx); await pg.evaluate(AGE); await pg.close(); pg = await open_(s, ctx); await pg.wait_for_timeout(4500); await pg.close()
            s.rule = down; pg = await open_(s, ctx, 12); m2 = await pg.evaluate(MARKS, CODE); await pg.close(); check("o7_a_repair_cut_short_changes_nothing", pg.up and m2 == m, m2)
            s.rule = lambda p: None; pg = await open_(s, ctx); await pg.wait_for_timeout(4500); m3 = await pg.evaluate(MARKS, CODE); c = await pg.evaluate(CACHES); await pg.close(); r = await offline(s, ctx)
            check("o7_the_whole_set_is_replaced_at_the_next_good_signal", one(r, 900) and c.get('sfc-shell-v900-2'), [r, c]); check("o7_the_page_that_is_open_keeps_the_set_it_has", m3 == m, m3)
            s.rule = lambda p: None; pg = await open_(s, ctx); await pg.evaluate(AGE); await pg.close(); s.log.clear(); pg = await open_(s, ctx); await pg.wait_for_timeout(4500); await pg.close(); n1 = len([x for x in s.log if x in CODE])
            s.log.clear(); pg = await open_(s, ctx); await pg.wait_for_timeout(3500); c = await pg.evaluate(CACHES); await pg.close(); again = [x for x in s.log if x in CODE]
            check("o7_a_set_that_matches_is_compared_once_and_then_never_asked_for_again", n1 >= len(CODE) and not again and len(c) == 1, [n1, again, c])
            await (pg := await open_(s, ctx)).evaluate("(async () => { for (const k of await caches.keys()) await caches.delete(k); })()"); await pg.close(); pg = await open_(s, ctx); up = pg.up; await pg.wait_for_timeout(5500); await pg.close(); r = await offline(s, ctx)
            check("o1_files_cleared_by_the_phone_come_back_as_a_whole_set", up and one(r, 900), [up, r]); await end(s, ctx)
        parts['repair'] = repair

        async def data():   # O2: the signal fails, stalls, crawls or answers wrongly in the middle of today's data
            s, ctx = await used(); BUILT = "(document.body.dataset.ready === '1' && sfcT.D.built) || null"; was = json.loads(open(os.path.join(WEB, 'data/app.json')).read())['built']
            newer = lambda b: re.sub(rb'"built": ?"[^"]+"', b'"built":"2026-12-11T20:01Z"', b, count=1) if len(b) > 1000 else b
            for m, name, limit in (('half', 'cut_in_the_middle', 6), ('stall', 'that_stalls_half_way', 14), ('cut', 'cut_short_with_a_length_that_fits', 6), ('login', 'that_is_a_login_page', 6)):
                s.rule = lambda p, m=m: m if p in ('data/app.json', 'data/wind.json') else None
                # Preserve the full open time (including any existing worker retry) as the only timing criterion.
                marks = []
                t = time.time(); pg = await open_(s, ctx, 20, marks=marks); took = time.time() - t
                got = await pg.evaluate(BUILT); w = await until(pg, "sfcT.W && sfcT.W.T.length > 0", max(4, limit - took)); check(f"o2_data_{name}_gives_way_to_the_saved_copy", pg.up and took < limit and got == was and w, [m, took, pg.up, got, w])
                marks.append(('ready' if pg.up else 'ready timeout', t + took))
                phases = ', '.join(f'{label} {end-start:.3f}s' for (_, start), (label, end) in zip([('start', t)] + marks, marks))
                print(f'NOTE offline data {m}: {phases}, total {took:.3f}s (limit <{limit}s)', flush=True)
                await pg.close()
            s.rule = lambda p: 'down' if p.startswith('data/') else None; pg = await open_(s, ctx); check("o2_none_of_those_answers_was_saved", pg.up and await pg.evaluate(BUILT) == was, None); await pg.close()
            big, s.body = s.body, None
            s.body = lambda p, n: newer(big(p, n)) if p == 'data/app.json' else big(p, n)
            s.rule = lambda p: 'crawl' if p == 'data/app.json' else None; t = time.time(); pg = await open_(s, ctx, 30); await until(pg, '(' + BUILT + ') === "2026-12-11T20:01Z"', 30); took = time.time() - t; got = await pg.evaluate(BUILT)   # (the saved chart shows until then)
            check("o2_a_slow_download_still_brings_the_days_chart", pg.up and took > 11 and got == "2026-12-11T20:01Z", [took, got]); await pg.close()
            s.rule = down; pg = await open_(s, ctx, 12); check("o2_and_it_is_the_saved_copy_from_then_on", await pg.evaluate(BUILT) == "2026-12-11T20:01Z", None); await pg.close(); await end(s, ctx)
        parts['data'] = data

        async def first():   # O4: one visit, then no signal. O7: a first visit whose install is cut
            s, ctx = await phone(); s.age = 600; pg = await open_(s, ctx); await until(pg, CTRL, 40); await pg.wait_for_timeout(2500); n = len(pg.navs); await pg.close()
            twice = {f: s.log.count(f) for f in ('data/now.json', 'data/wind.json', 'data/bait.json', 'data/landings.json', 'data/currents.json', 'data/curfc.json')}
            s.rule = down; pg = await open_(s, ctx, 12); off = pg.up; ok = await until(pg, "!!(sfcT.W && sfcT.NOW && sfcT.C && sfcT.BAIT !== null)", 5); home = await pg.evaluate("document.querySelector('#home').innerText"); left = await pg.evaluate("caches.open('sfc-data').then(c => c.keys()).then(k => k.map(r => r.url.split('/').pop()).sort())")
            w = await pg.evaluate("new Promise(ok => { const w = new Worker('depthwork.js'); w.onerror = e => ok(e.message || 'failed'); setTimeout(() => ok('runs'), 2000); })"); await pg.close(); pg = await ctx.new_page(); t = []
            for f in ('terms.html', 'privacy.html'): await pg.goto(s.base + f, timeout=8000); t.append(len(await pg.inner_text('body')))
            await pg.close(); check("o1_the_depth_drawing_and_the_other_pages_work_with_no_signal", w == 'runs' and min(t) > 1000, [w, t])
            check("o4_after_one_visit_the_app_opens_with_no_signal_and_that_visits_wind_seas_buoys_and_currents", off and ok and all(f.split('/')[1] in left for f in twice), [off, ok, left, home[:200]])
            check("o4_the_page_is_not_reloaded_for_it", n == 1, n); check("o4_and_no_file_is_downloaded_twice", all(v <= 1 for v in twice.values()), twice); await end(s, ctx)
            s, ctx = await phone(); s.rule = lambda p: 'half' if p == 'fish/squid-96.webp' else None; pg = await open_(s, ctx); await pg.wait_for_timeout(8000); up, c = pg.up, await pg.evaluate(CACHES); await pg.close()
            s.rule = lambda p: None; pg = await open_(s, ctx); t = await until(pg, CTRL, 40); await pg.close(); r = await offline(s, ctx)
            check("o7_a_first_visit_cut_short_uses_nothing_and_the_next_one_keeps_all", up and not any(c.values()) and t and one(r, 900), [up, c, t, r]); await end(s, ctx)
        parts['first'] = first

        async def iphone():   # O2 in the iPhone app, which has no worker (native.js reads the data; Capacitor is played here)
            s, ctx = await phone(); real = await asyncio.to_thread(lambda: s.body('data/wind.json', 900).decode())
            await ctx.add_init_script("window.Capacitor = { isNativePlatform: () => true, nativePromise: () => new Promise(() => {}), Plugins: {} }; window.__m = 'ok'; window.__gap = 0;" + '''
              const real = window.fetch.bind(window); window.fetch = (i, o) => { const u = String(i && i.url || i); if (!u.includes('/data/wind.json') || !u.startsWith('https://')) return u.startsWith('https://') ? Promise.reject(new TypeError('no signal')) : real(i, o);
                if (window.__m === 'login') return Promise.resolve(new Response('<!DOCTYPE html><p>Log in</p>', { headers: { 'Content-Type': 'text/html' } }));
                const t = new TextEncoder().encode(window.__w), n = 6; let k = 0;
                return Promise.resolve(new Response(new ReadableStream({ start(c) { if (o && o.signal) o.signal.addEventListener('abort', () => { try { c.error(new Error('aborted')); } catch (e) {} }); },
                  async pull(c) { if (window.__m === 'stall' && k === 3) return new Promise(() => {}); if (k === n) return c.close(); if (window.__m === 'crawl') await new Promise(r => setTimeout(r, 2200)); const s = Math.ceil(t.length / n); c.enqueue(t.slice(k * s, ++k * s)); } }), { headers: { 'Content-Type': 'application/json' } })); };''')
            pg = await open_(s, ctx); ASK = "async ([m, w]) => { window.__m = m; window.__w = w; const t = Date.now(), r = await fetch('data/wind.json'); let j = null; try { j = await Promise.race([r.json(), new Promise((ok, no) => setTimeout(() => no(new Error('nothing for 15 seconds')), 15000))]); } catch (e) { j = String(e); } return [Math.round((Date.now() - t) / 1000), r.headers.get('X-SFC-Saved') !== null, j && j.tag, j && !!j.t0]; }"
            w = lambda tag: json.dumps({**json.loads(real), "t0": 1, "tag": tag}); a = await pg.evaluate(ASK, ['ok', w('one')]); b2 = await pg.evaluate(ASK, ['stall', w('two')]); c = await pg.evaluate(ASK, ['login', w('three')]); d = await pg.evaluate(ASK, ['crawl', w('four')])
            check("o2_iphone_app_a_download_that_stalls_gives_way_to_the_saved_copy_within_10_seconds", a[1:3] == [False, 'one'] and b2[1:3] == [True, 'one'] and b2[0] <= 11, [a, b2])
            check("o2_iphone_app_a_login_page_is_not_kept", c[1:3] == [True, 'one'], c); check("o2_iphone_app_a_slow_download_gets_through", d[0] >= 11 and d[1:3] == [False, 'four'], d); await end(s, ctx)
        parts['iphone'] = iphone

        a, v = re.search(r"const APP = '([\d.]+)'", read('sw.js')), re.search(r"""\bVERSION ?= ?["']([\d.]+)""", read('app.js'))
        check("o7_the_version_in_sw_js_is_the_version_in_app_js", a and a.group(1) == v.group(1), [a and a.group(1), v.group(1)])
        async def part(k):
            t = time.time()
            try: await asyncio.wait_for(parts[k](), 400)   # (a page that never opened answers nothing: said here, not by the runner's limit)
            except Exception as e: check(f"{k}_ran_to_the_end", False, f"{type(e).__name__}: {str(e)[:300]}")
            print(f"  ({k}: {time.time() - t:.0f} s)", flush=True)
        for ks in (('update', 'repair'), ('page',), ('data',), ('first', 'iphone')): await asyncio.gather(*[part(k) for k in ks if not ONLY or k in ONLY])   # (each phone has its own server; the two with nothing timed run side by side)
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0

if __name__ == "__main__":
    code = asyncio.run(main()); sys.stdout.flush(); os._exit(code)
