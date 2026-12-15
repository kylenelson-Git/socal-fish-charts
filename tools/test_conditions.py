"""The app under conditions the pinned day doesn't have: each variant of the pinned data (tools/make_fixture_variant.py: calm, gale,
cloudy, cold bay, summer, now.json missing, the two DST change nights, the year boundary, history days with t16) and the pinned day
itself, at 320x640 and 390x844, in the Day and Night looks (Night vision on gale and nonow; Bright sun on the pinned day and the cold
bay). On each: Home, the Map with the Temps layer (best guess, then the latest satellite day), and Plan, each with tools/ui_checks.py:
  - no visible "NaN", "undefined", "null" or "Infinity";
  - nothing wider than the screen (no sideways scroll, no visible element past the right edge);
  - no page errors and no console errors;
  - in a light look (Day, Bright sun), Home's map card has no dark hole: at most 1% of its water under 12% luma.
One browser for the whole run (a few pages at a time in it, --jobs). With page.route every data request is answered from the variant's
folder (else the fixture) and the site's own files from web/ on disk (the server at URL only for anything else), and the clock is pinned
per variant with page.clock, so no server restarts. A page whose Home doesn't start within 30 s is loaded once more (a slow machine),
and the first try's state is printed as RETRY; a second miss fails.

Known bug (tools/suites.json "bugs", test_conditions_bay.py): water colder than Home's scale (San Diego Bay) draws near-black on Home in
a light look until the Home bay wash fix lands. It shows on the cold-bay variant and on the pinned day itself at 320 px. Here the dark
hole check prints KNOWN (with its numbers) on every variant, and tools/test_conditions_bay.py runs it as a failure.
    python3 tools/run_gate.py --only test_conditions.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_conditions.py)
    python3 tools/test_conditions.py URL --only gale,coldbay --looks day --jobs 3"""
import argparse, asyncio, datetime, json, mimetypes, os, shutil, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.async_api import async_playwright
import make_fixture_variant as mfv
import ui_checks

PICKS = {'day': {'screen': 'day'}, 'sun': {'screen': 'sun'}, 'night': {'screen': 'night', 'nightRed': False}, 'nv': {'screen': 'night', 'nightRed': True}}
SIZES = [(320, 640), (390, 844)]
EXTRA = {'gale': ['nv'], 'nonow': ['nv'], 'pinned': ['sun'], 'coldbay': ['sun']}   # looks beyond Day and Night (sun: 390 only)
KNOWN = {'home_dark_water': 'water colder than the scale draws near-black on Home in a light look: the Home bay wash fix '
                            '(plans/home-bay-and-latest-dates.md, option A), tools/test_conditions_bay.py'}
NO_ALERTS = {'features': []}

fails, passes, known = [], 0, []
FILES = {}   # path -> bytes (read once)
WEB = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web'))   # (in the gate: its copy of the site, minified with --minified)
mimetypes.add_type('application/javascript', '.js'); mimetypes.add_type('application/manifest+json', '.webmanifest')


class Out:
    """One page's lines, printed together when it's done (pages run side by side)."""
    def __init__(self): self.lines = []

    def check(self, name, probs, known_key=None):
        global passes
        if not probs:
            passes += 1; self.lines.append(f'PASS {name}'); return
        if known_key in KNOWN:
            known.append(name); self.lines.append(f'KNOWN {name}: {probs[0]} [known bug: {KNOWN[known_key]}]'); return
        fails.append(name); self.lines.append(f'FAIL {name}: ' + ' | '.join(probs)[:900])

    def flush(self):
        print('\n'.join(self.lines), flush=True); self.lines = []


async def run(base, only=None, looks=None, strict_known=False, probe=False, jobs=3):
    if strict_known:
        KNOWN.clear()
    tmp = tempfile.mkdtemp(prefix='scb-variants-')
    t0 = time.monotonic()
    try:
        names = [n for n in (only or ['pinned', *mfv.VARIANTS]) if n != 'pinned']
        vs = mfv.build(tmp, names) if names else {}
        if not only or 'pinned' in only:
            vs = {'pinned': {'dir': None, 'clock_utc': mfv.fixture_clock().strftime('%Y-%m-%dT%H:%M:%SZ'), 'missing': [], 'alerts': None,
                             'note': 'the pinned day as it is (the control)', 'files': []}, **vs}
        fixdir = mfv.fixture_dir()
        print(f'variants in {tmp}:', flush=True)
        for vname, v in vs.items():
            print(f'  {vname}: clock {v["clock_utc"]}; {v["note"]}', flush=True)
        work = []
        for vname, v in vs.items():
            combos = [(vp, lk) for vp in SIZES for lk in (looks or ['day', 'night'])]
            for lk in EXTRA.get(vname, []):
                if not looks:
                    combos += [((390, 844), lk)] if lk == 'sun' else [(vp, lk) for vp in SIZES]
            work += [(vname, v, vp, lk) for vp, lk in combos]
        async with async_playwright() as p:
            b = await p.chromium.launch()
            gate = asyncio.Semaphore(max(1, jobs))

            async def task(vname, v, vp, lk):
                async with gate:
                    at = datetime.datetime.fromisoformat(v['clock_utc'].replace('Z', '+00:00'))
                    out = Out()
                    for attempt in (1, 2):
                        r = await one(b, base, vname, v, fixdir, at, vp, lk, probe, out, last=attempt == 2)
                        if r != 'retry': break
                    out.flush()
            await asyncio.gather(*(task(*w) for w in work))
            await b.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    secs = time.monotonic() - t0
    print(f'{passes} passed, {len(fails)} failed, {len(known)} known bugs, {len(work)} pages, in {secs:.0f} s', flush=True)
    if fails:
        print('FAILED: ' + json.dumps(fails), flush=True)
    return not fails


def body_of(path):
    if path not in FILES:
        FILES[path] = open(path, 'rb').read()
    return FILES[path]


async def one(b, base, vname, v, fixdir, at, vp, look, probe, out, last):
    tag = f'{vname}/{look}/{vp[0]}'
    ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              timezone_id='America/Los_Angeles')
    state = {'port': 2, **PICKS[look]}
    await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps(state))
                              + "); localStorage.setItem('sfc.ver', '\"0.31.0\"'); localStorage.setItem('sfc.portSet', '1'); } catch (e) {}")
    over, missing, alerts = set(v['files']), set(v['missing']), v['alerts'] or NO_ALERTS

    async def data(route):
        name = route.request.url.split('?')[0].rsplit('/', 1)[-1]
        if name in missing:
            return await route.fulfill(status=404, body='not found')
        path = os.path.join(v['dir'], name) if name in over else os.path.join(fixdir, name)
        if name.endswith('.json') and os.path.isfile(path):
            return await route.fulfill(status=200, content_type='application/json', body=body_of(path))
        await route.continue_()

    async def outside(route):
        u = route.request.url
        if u.startswith('https://api.weather.gov/alerts/active'):
            return await route.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts))
        if u.startswith(base) and not u.endswith('/sw.js'):
            rel = u[len(base):].split('?')[0].split('#')[0] or 'index.html'
            path = os.path.normpath(os.path.join(WEB, *rel.split('/')))   # (normpath, not realpath: the gate's site copy is links)
            if path.startswith(WEB + os.sep) and os.path.isfile(path):   # the site's own files straight from disk: fast, and never a refused connection
                return await route.fulfill(status=200, content_type=mimetypes.guess_type(path)[0] or 'application/octet-stream', body=body_of(path))
            return await route.continue_()
        await route.abort()
    await ctx.route('**/*', outside)
    await ctx.route('**/data/*', data)   # (the later route is asked first)
    pg = await ctx.new_page()
    errs = ui_checks.watch(pg)
    await pg.clock.set_system_time(at)
    try:
        await pg.goto(base + 'index.html', wait_until='domcontentloaded')
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        for _ in range(150):   # (home.js may come after data-ready; wait_for_function can't poll here: the page's CSP has no unsafe-eval)
            if await pg.evaluate("!!(window.sfcT && sfcT.home && sfcT.home.go)"): break
            await pg.wait_for_timeout(200)
        else:
            st = await pg.evaluate("({ homeUp: !!window.sfcHomeUp, sfcT: !!window.sfcT, home: !!(window.sfcT && sfcT.home), ready: document.body.dataset.ready || null })")
            why = f'Home (sfcT.home) never started: {json.dumps(st)}; errors: {json.dumps(errs)[:600]}'
            if not last:
                out.lines.append(f'RETRY {tag}: {why}')
                return 'retry'
            raise RuntimeError(why)
        await pg.wait_for_timeout(700)
        sd = await pg.evaluate('document.documentElement.dataset.sd || null')
        out.check(f'{tag}: the_look_is_{look}', [] if sd == look else [f'the page is in look {sd}'])
        await page_checks(pg, f'{tag}: home', errs, out)
        if look in ('day', 'sun'):
            if probe:
                out.lines.append(f'PROBE {tag} ' + json.dumps(await ui_checks.dark_water_stats(pg)))
            out.check(f'{tag}: home_map_card_has_no_dark_hole', await ui_checks.dark_water(pg), 'home_dark_water')
        await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(400)
        await pg.evaluate("document.querySelector('#modes [data-mode=temps]').click()"); await pg.wait_for_timeout(1000)
        on = await pg.evaluate("(() => { const b = document.querySelector('#modes [data-mode=temps]'); return !!b && b.classList.contains('on'); })()")
        out.check(f'{tag}: map_temps_layer_on', [] if on else ['the Temps button is not on'])
        await page_checks(pg, f'{tag}: map_temps_best_guess', errs, out)
        has_sat = await pg.evaluate("(() => { const b = document.querySelector('#srcPick [data-src=sat]'); if (!b || !b.getClientRects().length) return false; b.click(); return true; })()")
        if has_sat:
            await pg.wait_for_timeout(1000)
            await page_checks(pg, f'{tag}: map_temps_latest_satellite', errs, out)
        await pg.evaluate("sfcT.home.go('plan')"); await pg.wait_for_timeout(1000)
        await page_checks(pg, f'{tag}: plan', errs, out)
    except Exception as e:
        out.check(f'{tag}: ran', [f'{type(e).__name__}: {str(e)[:500]}'])
    finally:
        await ctx.close()


async def page_checks(pg, name, errs, out):
    await pg.evaluate("window.scrollTo(0, 0)")
    out.check(f'{name}: no_NaN_undefined_null_Infinity', await ui_checks.bad_words(pg))
    out.check(f'{name}: nothing_wider_than_the_screen', await ui_checks.overflow(pg))
    got = list(errs); errs.clear()
    out.check(f'{name}: no_console_or_page_errors', [f'{k}: {t}' for k, t in got])


def main(argv=None, only=None, strict_known=False):
    ap = argparse.ArgumentParser()
    ap.add_argument('base', nargs='?', default='http://127.0.0.1:8796/')
    ap.add_argument('--only'); ap.add_argument('--looks'); ap.add_argument('--probe', action='store_true')
    ap.add_argument('--jobs', type=int, default=3, help='pages at a time in the one browser')
    a = ap.parse_args(argv)
    ok = asyncio.run(run(a.base, only or (a.only.split(',') if a.only else None), a.looks.split(',') if a.looks else None, strict_known, a.probe, a.jobs))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
