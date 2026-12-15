"""v0.36.18: Home's picture and water outside its scale, the Temps map's scale over water only, and dates on the Temps bar's labels
(plans/home-bay-and-latest-dates.md, approved by Kyle Dec 15).
- Home's picture keeps its fit (fitRange) on open water. Water colder than the scale (San Diego Bay in December) draws as the cold end
  color washed 60% toward the look's own wash color (Day's cream, white in Night; Night vision toward its black, so it stays red-dim),
  never the raw end color that read near-black. The scale gets a washed cap and "<lo°F" only when such water is in the picture (">hi°F"
  for water warmer than it); none when all the water is inside the scale.
- The Temps map's stretch (computeRange) counts water only, as Home's picture does, so land never pulls its scale.
- The Temps bar's buttons and its folded line carry the picture's date: "Best guess · Dec 11" (the day the map was made),
  "Latest satellite · Dec 9", an older slider day "Satellite · Dec 6", "Water color · Nov 29–Dec 7". No date when the data has none.
    python3 tools/run_gate.py --only test_home_bay.py      (or serve web/ with the fixture's data, then: python3 tools/test_home_bay.py http://127.0.0.1:PORT/)"""
import asyncio, base64, datetime, json, os, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAIT_SHOTS', os.environ.get('HOME_SHOTS', '/tmp/home-shots')); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment (12:15 PM in San Diego)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)

# ---- the temperatures as served, changed in a box (the chart's grid: [lat0, lon0] at its south-west corner, res degrees a step)
CODES = {'t15': (50.0, 0.15), 't8': (55.0, 0.1)}
def paint(body, boxes=(), every=None):
    g = body['grid']
    for key in ('temp15', 'temp'):
        s = body.get(key)
        if not s: continue
        kind, b = s.split(':', 1); a, st = CODES[kind]; u = bytearray(base64.b64decode(b))
        code = lambda f: max(0, min(254, round((f - a) / st)))
        if every is not None:
            for k in range(len(u)):
                if u[k] != 255: u[k] = code(every)
        for la0, la1, lo0, lo1, f in boxes:
            for j in range(int((la0 - g['lat0']) / g['res']), int((la1 - g['lat0']) / g['res']) + 1):
                for i in range(int((lo0 - g['lon0']) / g['res']), int((lo1 - g['lon0']) / g['res']) + 1):
                    u[j * g['nx'] + i] = code(f)
        body[key] = f"{kind}:{base64.b64encode(bytes(u)).decode()}"
BAY = (32.62, 32.71, -117.15, -117.08, 66.0)        # San Diego Bay (and a strip of the city around it), 66 °F: NOAA's Broadway Pier read 65.5-66.4 on Dec 13
WARM = (32.82, 32.85, -117.48, -117.44, 76.0)       # a small warm patch offshore of Mission Bay (under 2% of the picture)
INLAND = (32.55, 33.20, -117.05, -116.60, 56.0)     # all land: the grid runs on over it
BAY_PT = (32.645, -117.125)                         # a point in the bay (the chart's own coastline: water between Silver Strand and National City)

LOOKS = {"day": {"screen": "day"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
RGB = r"rgb\((\d+),\s*(\d+),\s*(\d+)\)"
PIC = """([la, lo]) => { const c = document.querySelector('#homePic'), sc = document.querySelector('#picScale'), xy = sfcT.home.picXY ? sfcT.home.picXY(la, lo) : null;
  const dpr = c.width / c.clientWidth, px = xy ? [...c.getContext('2d').getImageData(Math.round(xy[0] * dpr), Math.round(xy[1] * dpr), 1, 1).data].slice(0, 3) : null;
  return { px, xy, lo: sc.querySelector('.hslo').textContent, hi: sc.querySelector('.hshi').textContent, bar: sc.querySelector('.hsbar').style.background, shown: !sc.hidden,
    aria: c.getAttribute('aria-label'), range: sfcT.home.picRange, sd: document.documentElement.dataset.sd, t: sfcT.temp(la, lo),
    land: getComputedStyle(document.documentElement).getPropertyValue('--hpic-land').trim() }; }"""
def stops(bar): return [tuple(map(int, m)) for m in re.findall(RGB, bar)]
near = lambda a, b, d=14: a is not None and b is not None and all(abs(x - y) <= d for x, y in zip(a, b))
lum = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, data=None, vp=(390, 844), path="index.html", wait=1200, extra=""):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.portSet', '1');"
                f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, **(state or {})}))}); {extra} }} catch (e) {{}}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if data:
                async def changed(route):
                    resp = await route.fetch(); body = json.loads(await resp.text()); data(body)
                    await route.fulfill(response=resp, body=json.dumps(body))
                await pg.route("**/data/app.json*", changed)
            await pg.goto(BASE + path, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(wait)
            return ctx, pg, errs

        # ---- 1. Home's picture: the cold bay is washed, never the end color, in each look; the scale says "<lo"
        for name, look in LOOKS.items():
            ctx, pg, errs = await page(state=look, data=lambda d: paint(d, [BAY]))
            r = await pg.evaluate(PIC, list(BAY_PT)); st = stops(r['bar'])
            await pg.screenshot(path=f"{OUT}/bay-{name}.png")
            cap = st[0] if st else None; end = next((c for c in st if c != cap), None)   # the cap, then the ramp's own cold end
            check(f"{name}: the test point is bay water at 66 °F, under the scale", r['t'] is not None and r['t'] < 67 and r['range'] and r['range'][0] > 67, r)
            check(f"{name}: the scale shows a cold cap and '<' on its low end", r['shown'] and r['lo'].startswith('<')
                  and cap is not None and cap != end, {k: r[k] for k in ('lo', 'hi', 'bar')})
            check(f"{name}: water under the scale draws as the cap's washed color, not the end color", near(r['px'], cap) and not near(r['px'], end, 20), {'px': r['px'], 'cap': cap, 'end': end})
            if name == 'nv':
                check("nv: the wash stays red and dim (toward Night vision's black, never toward white)", r['px'] is not None and r['px'][2] <= 8 and r['px'][1] <= r['px'][0]
                      and max(r['px']) <= max(end), {'px': r['px'], 'end': end})
            else:
                check(f"{name}: the washed bay is lighter than the scale's cold end (it never reads as a dark hole)", r['px'] is not None and lum(r['px']) > lum(end) + 60, {'px': r['px'], 'end': end})
            check(f"{name}: the picture's label says some water is colder than the scale", 'colder than' in (r['aria'] or ''), r['aria'])
            check(f"{name}: no page errors", not errs, errs); await ctx.close()

        # ---- 2. warm water over the scale: '>' and a warm cap; all water inside: no cap, no '<' or '>'
        ctx, pg, errs = await page(state=LOOKS['day'], data=lambda d: paint(d, [WARM]))
        r = await pg.evaluate(PIC, [32.835, -117.46]); st = stops(r['bar'])
        check("warm water over the scale: '>' on the high end and a washed warm cap", r['hi'].startswith('>') and r['range'][1] < 75 and len(st) > 10 and st[-1] == st[-2] != st[-3]
              and near(r['px'], st[-1]), {**{k: r[k] for k in ('lo', 'hi', 'range', 'px')}, 'stops': st}); await ctx.close()
        ctx, pg, errs = await page(state=LOOKS['day'], data=lambda d: paint(d, every=70.1))
        r = await pg.evaluate(PIC, list(BAY_PT))
        check("all the water inside the scale: no cap, no '<' or '>', the scale as before", r['shown'] and not r['lo'].startswith('<') and not r['hi'].startswith('>')
              and len(stops(r['bar'])) == 9 and 'colder' not in (r['aria'] or ''), r); await ctx.close()
        # today's real data (the fixture): the scale reads as numbers either way
        ctx, pg, errs = await page(state=LOOKS['day'])
        r = await pg.evaluate(PIC, list(BAY_PT))
        check("the fixture's own day: a scale with numbers on both ends", r['shown'] and re.fullmatch(r"[<]?\d+\.\d°F", r['lo']) and re.fullmatch(r"[>]?\d+\.\d°F", r['hi']), r); await ctx.close()

        # ---- 3. the Temps map's stretch counts water only: cold land doesn't pull its scale (the same rule as Home's picture)
        ctx, pg, errs = await page(state={"mode": "temps", "ov": "temp", "stretch": True, "legMini": False}, data=lambda d: paint(d, [INLAND]), path="index.html#map", wait=2000)
        await pg.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: 32.85, lon: -117.2, z: 10 } }))"); await pg.wait_for_timeout(1200)
        rg = await pg.evaluate("sfcT.range"); land = await pg.evaluate("sfcT.temp(32.9, -116.9)")
        check("temps map: the scale ignores land (56 °F inland, the water's scale stays over 60)", land is not None and land < 57 and rg[0] > 60, {'range': rg, 'inland': land}); await ctx.close()

        # ---- 4. the Temps bar's labels carry the picture's date
        BAR = """() => ({ fold: document.querySelector('#dayBar .barsum').textContent.trim(), best: document.querySelector('#srcPick [data-src=best]').textContent.trim(),
          sat: document.querySelector('#srcPick [data-src=sat]').textContent.trim(), folded: document.querySelector('#dayBar').classList.contains('folded') })"""
        FIT = """() => { const bar = document.querySelector('#dayBar').getBoundingClientRect(), s = document.querySelector('#dayBar .barsum');
          return { btns: [...document.querySelectorAll('#srcPick button')].map(b => { const r = b.getBoundingClientRect(); return { t: b.textContent, sw: b.scrollWidth, cw: b.clientWidth, right: r.right, h: r.height }; }),
            barRight: bar.right, sumSw: s.scrollWidth, sumCw: s.clientWidth }; }"""
        async def fold(pg, on):
            f = await pg.evaluate("document.querySelector('#dayBar').classList.contains('folded')")
            if f != on: await pg.evaluate("document.querySelector('#dayBar .barfold').click()"); await pg.wait_for_timeout(250)
        for vp in ((390, 844), (320, 568)):
            ctx, pg, errs = await page(state={"mode": "temps", "ov": "temp", "fold": {}}, path="index.html#map", wait=2000, vp=vp); w = vp[0]
            o = await pg.evaluate(BAR)
            check(f"{w}: best guess button: 'Best guess · Dec 11' (the day the map was made)", o['best'] == 'Best guess · Dec 11', o)
            await fold(pg, True); o = await pg.evaluate(BAR)
            check(f"{w}: folded, best guess: '🌡 Best guess · Dec 11'", o['fold'].endswith('Best guess · Dec 11') and 'Temperature' not in o['fold'], o)
            await pg.screenshot(path=f"{OUT}/bar-best-folded-{w}.png")
            await fold(pg, False)
            await pg.evaluate("document.querySelector('#srcPick [data-src=sat]').click()"); await pg.wait_for_timeout(1500)
            o = await pg.evaluate(BAR)
            check(f"{w}: the newest satellite day: the button reads 'Latest satellite · Dec 9'", o['sat'] == 'Latest satellite · Dec 9', o)
            fit = await pg.evaluate(FIT)
            check(f"{w}: both buttons show whole inside the bar (nothing cut)", all(x['sw'] <= x['cw'] + 1 and x['right'] <= fit['barRight'] + 0.5 and x['h'] >= 44 for x in fit['btns']), fit)
            await pg.screenshot(path=f"{OUT}/bar-sat-open-{w}.png")
            await fold(pg, True); o = await pg.evaluate(BAR); fit = await pg.evaluate(FIT)
            check(f"{w}: folded, newest satellite day: 'Latest satellite · Dec 9', shown whole", o['fold'].endswith('Latest satellite · Dec 9') and fit['sumSw'] <= fit['sumCw'] + 1, [o, fit])
            await pg.screenshot(path=f"{OUT}/bar-sat-folded-{w}.png")
            await fold(pg, False)
            await pg.evaluate("(() => { const s = document.querySelector('#daySlider'); s.value = 2; s.dispatchEvent(new Event('input', { bubbles: true })); })()"); await pg.wait_for_timeout(800)
            await fold(pg, True); o = await pg.evaluate(BAR)
            check(f"{w}: an older day on the slider: 'Satellite · Dec 6', never 'Latest'", o['fold'].endswith('Satellite · Dec 6') and 'Latest' not in o['fold'] and o['sat'] == 'Satellite · Dec 6', o)
            await fold(pg, False)
            await pg.evaluate("document.querySelector('#ovPick [data-ov=chl]').click()"); await pg.wait_for_timeout(800)
            await fold(pg, True); o = await pg.evaluate(BAR); fit = await pg.evaluate(FIT)
            check(f"{w}: folded, water color: 'Water color · Nov 29–Dec 7', shown whole (two lines on a narrow phone, never cut)", o['fold'].endswith('Water color · Nov 29–Dec 7') and fit['sumSw'] <= fit['sumCw'] + 1, [o, fit])
            await pg.screenshot(path=f"{OUT}/bar-chl-folded-{w}.png")
            check(f"{w}: no page errors", not errs, errs); await ctx.close()
        # the date's rules, from the data itself: no date when there's none, never a wrong one; ranges across months and the new year
        ctx, pg, errs = await page(path="index.html#map")
        L = await pg.evaluate("""() => { const f = sfcT.labels || {}; const s = f.span || (() => 'missing'), m = f.made || (() => 'missing');
          return { one: s(['Dec 11']), month: s(['Dec 2', 'Dec 5', 'Dec 11']), two: s(['Nov 29', 'Dec 3']), year: s(['Dec 28', 'Dec 31', 'Jan 3']), none: s([]), nul: s(null),
            bad: s(['Dec 2', 'soon']), same: s(['Dec 4', 'Dec 4']),
            made: m('2026-12-11T19:35Z'), lateUtc: m('2026-12-12T03:10Z'), madeNone: m(undefined), madeBad: m('yesterday'), sat: (f.sat || (() => 'missing'))('2026-12-09'), satBad: (f.sat || (() => 'missing'))('Dec 9') }; }""")
        check("dates: one day, one month, two months, across the new year", L['one'] == 'Dec 11' and L['month'] == 'Dec 2–11' and L['two'] == 'Nov 29–Dec 3' and L['year'] == 'Dec 28–Jan 3' and L['same'] == 'Dec 4', L)
        check("dates: none, or anything unreadable, gives no date (never a wrong one)", L['none'] == '' and L['nul'] == '' and L['bad'] == '' and L['madeNone'] == '' and L['madeBad'] == '' and L['satBad'] == '', L)
        check("dates: the day the map was made is San Diego's (a 7:10 PM build on Dec 11 is Dec 11, not the 12th in UTC)", L['made'] == 'Dec 11' and L['lateUtc'] == 'Dec 11' and L['sat'] == 'Dec 9', L)
        await ctx.close()
        # an old build with no date on it (old cached data): the labels as before, no date
        ctx, pg, errs = await page(state={"mode": "temps", "ov": "chl", "fold": {"temps": True}}, data=lambda d: (d.pop('built', None), d['chl'].update(days=[])), path="index.html#map", wait=2000)
        o = await pg.evaluate(BAR)
        check("old data with no dates: 'Water color' and 'Best guess' with no date", o['fold'].endswith('Water color') and o['best'] == 'Best guess', o); await ctx.close()
        # a refresh with a new build: the best guess's date follows it
        state = {"n": 0}
        def newer(d):
            state["n"] += 1
            if state["n"] > 1: d['built'] = '2026-12-12T17:05Z'
        ctx, pg, errs = await page(state={"mode": "temps", "ov": "temp", "fold": {}}, data=newer, path="index.html#map", wait=2000)
        a0 = (await pg.evaluate(BAR))['best']
        await pg.evaluate("sfcT.refresh ? sfcT.refresh() : null"); await pg.wait_for_timeout(1500)
        a1 = (await pg.evaluate(BAR))['best']
        check("a refresh with a new build moves the best guess's date", a0 == 'Best guess · Dec 11' and a1 == 'Best guess · Dec 12', [a0, a1, errs]); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else ""))
    sys.exit(1 if fails else 0)

asyncio.run(main())
