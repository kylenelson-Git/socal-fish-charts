"""Larger text (Kyle's live review, Dec 15, 2026; plans/design-b-dec15.md, part 2). At 1.3x, Home clipped "SLIGHT UPH", the tide time and broke
"MISSI/ON BAY". Settings gets "Larger text": Normal, Large (1.15x), Larger (1.3x), saved with the other settings (localStorage; Backup holds no settings).
Every px font size scales through --ts on the root (the step times the browser's own text size).
  1. the setting: three steps in the Screen card, Normal first; a tap saves at once and survives a reload;
  2. text grows by the step on Home, Plan, a map sheet (Layers), Log book, Groups and Settings;
  3. at 390 and 320 px, in every look (Day, Bright sun, Night, Night vision), at every step: no text on Home is clipped (cut by its box or "…"),
     no word is broken across lines, and the page never scrolls sideways;
  4. the browser's own text size counts: a 20 px default makes Normal 1.25x.
Screenshots to $BAIT_SHOTS/design-b-<look>-<width>-<step>.png.
    python3 tools/run_gate.py --only test_text_size.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_text_size.py)"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAIT_SHOTS', '/tmp/bait-card'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
VERSION = re.search(r"const VERSION = '([^']+)'", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'app.js'), encoding='utf-8').read()).group(1)
fails, passes = [], 0
def check(name, ok, got=''):
    global passes
    if ok: passes += 1; print(f'PASS {name}')
    else: fails.append(name); print(f'FAIL {name}: {str(got)[:600]}')
LOOKS = {'day': {'screen': 'day'}, 'sun': {'screen': 'sun'}, 'night': {'screen': 'night', 'nightRed': False}, 'nv': {'screen': 'night', 'nightRed': True}}
STEPS = {'normal': 1, 'large': 1.15, 'larger': 1.3}
# every visible text on Home: cut by its own box or "…", outside a box that clips it, a word split over two lines, or the page wider than the screen
CLIP = r"""(sel => { const out = [], root = document.querySelector(sel);
  const leaves = [...root.querySelectorAll('*')].filter(e => e.getClientRects().length && !e.closest('[hidden], svg, canvas, .leaflet-container, #ports') && getComputedStyle(e).visibility !== 'hidden' && [...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim()));
  for (const e of leaves) {
    const cs = getComputedStyle(e), r = e.getBoundingClientRect(), t = e.textContent.trim().slice(0, 40);
    if ((cs.overflowX !== 'visible' || cs.textOverflow === 'ellipsis') && e.scrollWidth > e.clientWidth + 1) out.push(['cut', t, e.scrollWidth, e.clientWidth]);
    for (let a = e.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a); if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const ar = a.getBoundingClientRect();
      if (s.overflowX !== 'visible' && (r.right > ar.right + 1 || r.left < ar.left - 1)) out.push(['outside', t, Math.round(r.right - ar.right)]);
      if ((s.overflowY === 'hidden' || s.overflowY === 'clip') && (r.bottom > ar.bottom + 1 || r.top < ar.top - 1)) out.push(['below', t, Math.round(r.bottom - ar.bottom)]);
      break;
    }
    for (const n of e.childNodes) if (n.nodeType === 3) { const re = /\S+/g; let m; while ((m = re.exec(n.nodeValue))) {
      const g = document.createRange(); g.setStart(n, m.index); g.setEnd(n, m.index + m[0].length);
      const tops = new Set([...g.getClientRects()].filter(q => q.width > 0.5).map(q => Math.round(q.top))); if (tops.size > 1) out.push(['broken', m[0]]); } }
  }
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['page wider', document.documentElement.scrollWidth]);
  return out; })"""
MEDIAN = r"""(sel => { const root = document.querySelector(sel); if (!root) return null;
  const f = [...root.querySelectorAll('*')].filter(e => e.getClientRects().length && !e.closest('[hidden], svg, .leaflet-container') && [...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim())).map(e => parseFloat(getComputedStyle(e).fontSize)).sort((a, b) => a - b);
  return f.length ? f[f.length >> 1] : null; })"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state, vp=(390, 844), path='index.html', font=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
            init = "try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', %s); localStorage.setItem('sfc.state', %s); } catch (e) {}" % (json.dumps(json.dumps(VERSION)), json.dumps(json.dumps(state)))
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); pg.errs = []
            if font: cdp = await ctx.new_cdp_session(pg); await cdp.send('Page.setFontSizes', {'fontSizes': {'standard': font}})   # the browser's own text size setting
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + path, wait_until='domcontentloaded'); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
            return ctx, pg
        ports = None
        # ---- 1. the setting
        ctx, pg = await page({'screen': 'day', 'port': 2})
        names = await pg.evaluate("[...document.querySelectorAll('#port option')].map(o => [o.value, o.textContent])"); mb = next(v for v, t in names if t == 'Mission Bay')
        await ctx.close()
        base = {'port': int(mb)}
        ctx, pg = await page({**base, 'screen': 'day'}, path='index.html#settings')
        chips = await pg.evaluate("[...document.querySelectorAll('#textSize button')].map(b => [b.textContent.trim(), b.dataset.ts, b.classList.contains('on'), b.getAttribute('aria-pressed')])")
        check('three_steps_normal_large_larger_normal_on', [c[0] for c in chips] == ['Normal', 'Large', 'Larger'] and chips[0][2] and chips[0][3] == 'true', chips)
        card = await pg.evaluate("(() => { const b = document.querySelector('#textSize'); const c = b && b.closest('.hsetcard'); return c ? c.querySelector('h2').textContent : null; })()")
        check('in_the_screen_card', card == 'Screen', card)
        n0 = await pg.evaluate(MEDIAN, '#hset')
        await pg.click('#textSize [data-ts="1.15"]'); await pg.wait_for_timeout(300)
        st = await pg.evaluate("[JSON.parse(localStorage.getItem('sfc.state')).textSize, getComputedStyle(document.documentElement).getPropertyValue('--ts').trim(), document.querySelector('#textSize .on').dataset.ts]")
        check('a_tap_saves_at_once', st[0] == 1.15 and abs(float(st[1]) - 1.15) < .001 and st[2] == '1.15', st)
        n1 = await pg.evaluate(MEDIAN, '#hset')
        check('settings_text_grows_by_the_step', n0 and n1 and abs(n1 / n0 - 1.15) < .04, (n0, n1))
        await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
        st2 = await pg.evaluate("[getComputedStyle(document.documentElement).getPropertyValue('--ts').trim(), (document.querySelector('#textSize .on') || {}).dataset.ts]")
        check('it_survives_a_reload', abs(float(st2[0] or 0) - 1.15) < .001 and st2[1] == '1.15', st2)
        await ctx.close()
        # ---- 2. every section grows
        sizes = {}
        for step, k in (('normal', 1), ('larger', 1.3)):
            ctx, pg = await page({**base, 'screen': 'day', 'textSize': k})
            got = {'home': await pg.evaluate(MEDIAN, '#home')}
            for sec, sel in (('plan', '#hpage'), ('log', '#hpage'), ('groups', '#hpage'), ('settings', '#hset')):
                await pg.evaluate(f"location.hash = '#{sec}'"); await pg.wait_for_timeout(900)
                got[sec] = await pg.evaluate(MEDIAN, sel) or await pg.evaluate(MEDIAN, '#sheet')
            await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(900); await pg.click('#btnLayers'); await pg.wait_for_timeout(600)
            got['map sheet'] = await pg.evaluate(MEDIAN, '#p-layers')
            sizes[step] = got; check(f'no_page_errors_{step}', not pg.errs, pg.errs[:2]); await ctx.close()
        for sec in sizes['normal']:
            a, z = sizes['normal'][sec], sizes['larger'][sec]
            check(f'{sec.replace(" ", "_")}_text_grows_1_3x', a and z and abs(z / a - 1.3) < .06, (a, z))
        # ---- 3. Home never clips, every look, both widths, every step
        for look, ls in LOOKS.items():
            for w, h in ((390, 844), (320, 568)):
                for step, k in STEPS.items():
                    ctx, pg = await page({**base, **ls, 'textSize': k}, vp=(w, h))
                    full = await pg.evaluate("document.querySelector('#home').scrollHeight")
                    bad = await pg.evaluate(CLIP, '#home')
                    check(f'home_{look}_{w}_{step}_nothing_clips', not bad, bad[:6])
                    await pg.set_viewport_size({'width': w, 'height': max(h, full)}); await pg.wait_for_timeout(300)
                    await pg.screenshot(path=f'{OUT}/design-b-{look}-{w}-{step}.png')
                    check(f'home_{look}_{w}_{step}_no_page_errors', not pg.errs, pg.errs[:2])
                    await ctx.close()
        # ---- 4. the browser's own text size
        ctx, pg = await page({**base, 'screen': 'day'}, font=20)
        ts = await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--ts').trim()")
        check('a_20px_browser_default_makes_normal_1_25x', abs(float(ts or 0) - 1.25) < .01, ts)
        await ctx.close(); await b.close()
    print(f'{passes} passed, {len(fails)} failed')
    if fails: print('FAILED:', fails); sys.exit(1)
    print('ALL PASS')
asyncio.run(main())
