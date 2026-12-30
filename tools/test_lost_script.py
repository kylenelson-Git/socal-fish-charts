"""A part of the app that doesn't arrive (requirement O6): it is asked for once more by itself; if it still fails the screen says so, and a tap asks again. The page never goes
round and round, never turns into the browser's own error page, and never waits on "Loading today's data…" without a word.
    python3 tools/run_gate.py --only test_lost_script.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_lost_script.py)"""
import asyncio, json, os, sys, time
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('LOST_SHOTS')   # a folder for screenshots
TEXT, WAIT = "Part of the app didn’t load. Check your signal and tap to try again.", "Still loading. The signal is weak."
FILES = ['app.js', 'home.js', 'pages.js', 'logpage.js', 'friends.js', 'fish.js', 'native.js', 'vendor/leaflet.js', 'depth.js', 'relief.js', 'drift.js', 'app.css', 'home.css']
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:1500] if info is not None else ''}", flush=True)
STATE = """(() => { const m = document.querySelector('#partLost'), h = document.querySelector('#home'), r = m && m.getBoundingClientRect(); return { again: (performance.getEntriesByType('navigation')[0] || {}).type === 'reload', up: !!(document.querySelector('#ver') || {}).textContent, ready: document.body.dataset.ready === '1',
  home: !!h && !h.hidden && !!document.querySelector('#tiles .htile'), text: m ? m.textContent : '', seen: !!m && r.width > 200 && r.height >= 44 && r.bottom <= innerHeight && document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === m, stamp: (document.querySelector('#stamp') || {}).textContent }; })()"""
CONTRAST = """(() => { const s = getComputedStyle(document.querySelector('#partLost')), L = c => { const [r, g, b] = c.match(/[\\d.]+/g).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const a = L(s.color), b = L(s.backgroundColor); return [(Math.max(a, b) + .05) / (Math.min(a, b) + .05), s.color, s.backgroundColor]; })()"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(look='day', init='', clock=False):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({{ port: 0, screen: '{look}' }})); localStorage.setItem('sfc.sd', JSON.stringify({{ s: ['{look}'], t: [] }})); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); }} }} catch (e) {{}}" + init)
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.rule = lambda f, r: None; pg.asked = []; pg.opened = []
            if clock: await pg.clock.install()
            async def net(r):
                u = r.request.url
                if not u.startswith(BASE) or u.endswith('sw.js'): return await r.abort()
                f = u[len(BASE):].split('?')[0].split('#')[0]; pg.asked.append(f); x = pg.rule(f, r)
                if r.request.is_navigation_request(): pg.opened.append(1)
                if x == 'hang': return   # never answered
                if isinstance(x, str) and x != 'drop': return await r.fulfill(status=200, content_type='text/javascript', body=x)
                await (r.abort('connectionfailed') if x else r.continue_())
            await pg.route('**/*', net); return ctx, pg
        async def go(pg):
            pg.asked.clear(); pg.opened.clear(); await pg.goto(BASE + 'index.html', wait_until='commit', timeout=30000)
        async def until(pg, ok, s=20):
            end = time.time() + s; st = {}
            while time.time() < end:
                try:
                    st = await pg.evaluate(STATE)
                    if ok(st): return st
                except Exception: pass   # (opening again)
                await asyncio.sleep(.1)
            return st
        good = lambda s: s['up'] and s['ready'] and s['home'] and not s['text']

        # each part in turn: gone for good, then back
        ctx, pg = await page()
        for f in FILES:
            pg.rule = lambda g, r, f=f: 'drop' if g == f else None
            await go(pg); s = await until(pg, lambda s: s['text'] == TEXT, 15); await pg.wait_for_timeout(400); s = await pg.evaluate(STATE); n, times = len(pg.opened), pg.asked.count(f)
            check(f"without_{f}_it_is_asked_for_once_more_and_then_the_screen_says_so", s['text'] == TEXT and s['seen'] and n == 1 and times in (2, 3), [s, n, times])   # (3: boot.js asks for the code ahead of the page, and a browser may try again for the page when that one failed)
            if not s['text']: continue
            await pg.tap('#partLost'); await pg.wait_for_timeout(500); s = await until(pg, lambda s: s['text'] == TEXT, 5)
            pg.rule = lambda g, r: None; k = len(pg.opened); await pg.tap('#partLost'); s2 = await until(pg, good, 20)
            check(f"and_a_tap_with_{f}_back_opens_the_app", s['text'] == TEXT and k == 1 and good(s2), [s, k, s2])
        # lost once: nobody has to do anything
        for f in ('app.js', 'home.js', 'app.css'):
            left = [1]
            def once(g, r, f=f):
                if g == f and left[0]: left[0] = 0; return 'drop'
            pg.rule = once; await go(pg); await pg.wait_for_timeout(1500); s = await until(pg, lambda s: good(s) and s['again'], 20); await pg.wait_for_timeout(600); s = await pg.evaluate(STATE)
            ok = good(s)
            if not ok: s = {**s, 'state': await pg.evaluate("document.readyState"), 'no answer yet': await pg.evaluate("(l => [...document.querySelectorAll('script[src], link[rel=stylesheet]')].map(e => (e.src || e.href)).filter(u => !l.includes(u)).map(u => u.split('/').pop()))(performance.getEntriesByType('resource').filter(r => r.responseEnd).map(r => r.name))"), 'asked': pg.asked[-30:]}   # (again: without app.css the first opening is up too, and on a slow machine it was taken for the second, which was then still loading)
            check(f"{f}_lost_once_comes_by_itself", ok and len(pg.opened) == 2, [len(pg.opened), s])
        # it can be fetched, but never runs as a script (a filter, or a broken file): one try by itself, never round and round
        pg.rule = lambda g, r: 'drop' if g == 'home.js' and r.request.resource_type == 'script' else None; await go(pg); await pg.wait_for_timeout(6000); s = await pg.evaluate(STATE)
        check("a_file_that_never_runs_opens_the_page_again_only_once", s['text'] == TEXT and len(pg.opened) == 2, [s, len(pg.opened)])
        pg.rule = lambda g, r: None; await go(pg); await until(pg, good, 20)
        pg.rule = lambda g, r: "throw new Error('files of two releases')" if g == 'app.js' else None; await go(pg); s = await until(pg, lambda s: s['text'] == TEXT, 10)
        check("an_app_that_breaks_off_half_way_says_so_too", s['text'] == TEXT and len(pg.opened) == 2, [s, len(pg.opened)])
        # boot.js itself: nothing watches then, and the app still opens
        pg.rule = lambda g, r: 'drop' if g == 'boot.js' else None; await go(pg); s = await until(pg, lambda s: s['ready'] and s['home'], 20); check("without_boot_js_the_app_still_opens_with_home", s['up'] and s['ready'] and s['home'], s)
        if OUT: await pg.screenshot(path=f'{OUT}/fix-offline-lost-boot.png')
        await ctx.close()

        # private mode with no storage: no try by itself that could go round and round, only the message
        ctx, pg = await page(init="Object.defineProperty(window, 'sessionStorage', { get() { throw new Error('blocked'); } });"); pg.rule = lambda g, r: 'drop' if g == 'app.js' else None; await go(pg); s = await until(pg, lambda s: s['text'] == TEXT, 10)
        check("with_storage_blocked_the_message_comes_at_once", s['text'] == TEXT and len(pg.opened) == 1, [s, len(pg.opened)]); await ctx.close()

        # it reads in every look, also when the lost part is the style sheet
        for look in ('day', 'sun', 'night', 'nv'):
            ctx, pg = await page(look)
            for f, name in (('app.js', 'app'), ('home.js', 'home'), ('home.css', 'css')):
                if name != 'app' and look not in ('day', 'night'): continue
                pg.rule = lambda g, r, f=f: 'drop' if g == f else None; await go(pg); s = await until(pg, lambda s: s['text'] == TEXT, 15); await pg.wait_for_timeout(500); c = await pg.evaluate(CONTRAST) if s.get('text') else [0]
                check(f"the_message_reads_in_{look}_without_{f}", s.get('seen') and c[0] >= 5, [s, c])
                if OUT: await pg.screenshot(path=f'{OUT}/fix-offline-lost-{name}-{look}.png')
            await ctx.close()

        # a file that never answers: a word after 20 seconds, the offer to try again after 60, and nothing by itself
        ctx, pg = await page(clock=True); pg.rule = lambda g, r: 'hang' if g == 'app.js' else None; await go(pg); await pg.wait_for_timeout(1500); await pg.clock.run_for(21000); s = await pg.evaluate(STATE)
        check("a_file_that_doesnt_answer_the_screen_says_it_is_still_loading", s['text'] == WAIT and s['seen'], s)
        if OUT: await pg.screenshot(path=f'{OUT}/fix-offline-lost-slow-day.png')
        await pg.clock.run_for(41000); s = await pg.evaluate(STATE); check("and_after_a_minute_offers_to_try_again", s['text'] == TEXT and len(pg.opened) == 1, [s, len(pg.opened)]); await ctx.close()
        # today's data that never answers on a first visit (no worker yet): "Loading today's data…" ends in words and a Try again
        ctx, pg = await page(clock=True); pg.rule = lambda g, r: 'hang' if g == 'data/app.json' else None; await go(pg); await until(pg, lambda s: s['up'], 15); await pg.wait_for_timeout(1000); await pg.clock.run_for(31000); await pg.wait_for_timeout(800); s = await pg.evaluate(STATE)
        check("data_that_never_answers_is_said_within_half_a_minute", 'Couldn’t load today’s data' in (s['stamp'] or ''), s); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
