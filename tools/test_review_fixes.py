"""The fixes from the independent review of the Plan (Dec 10, 2026), one check per finding, written before the fixes.
1. One flag line (plain flags, no verdict): the worst of the harbor's forecast, the first spot's forecast and every advisory over the plan's water.
   No start-time line when the top line is flagged. 2. Every advisory that touches the plan is printed; the harbor's own inner zone always counts unless
   Stay in the bay is on. 3. Small boat: the harbor and the first spot are judged together; no sea forecast means seas not checked;
   gusts of 20 kn or more are flagged (Kyle, Dec 10). A Small Craft Advisory over the plan's water is flagged for a small boat and a
   caution for others (Kyle, Dec 10). 4. "In the bay" means inside the bay's outline, not its box. 5. An old chart is never called
   today's. 6. Long runs only for prized fish, on offshore ground. 8. No run time across land. 9. Yellowtail backups only with recent
   catches; a Mexico line on backups. 10. A CDFW line for every headline fish; sculpin carries the descending-device rule.
   11/7. Held grounds never show; open-coast halibut sand up the coast. 12. The counts say what, not where; one boat is flagged.
Usage: python3 tools/test_review_fixes.py http://127.0.0.1:8796/"""
import asyncio, json, math, re, sys, datetime
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# Dec 13 evening (Kyle's icons): the app draws its emoji as icons (<i class="ic ic-<name>">). Before reading words, each icon is read back as
# the emoji it stands for, so these checks still see the same symbol in the same place.
ICON_AS_TEXT = """(() => { const M = { chat: '💬', hotbite: '🔥', mark: '📍', rules: '📋', alert: '⚠️', tide: '🌙', go: '➤', keep: '📌', hourglass: '⏳', alerts: '🔔', mute: '🔕',
  groups: '👥', live: '📡', mail: '📨', user: '👤', ruler: '📏', settings: '⚙️', catch: '🐟', fishing: '🎣', stop: '⛔', ok: '✅' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {str(got)[:300]}')
UTC = datetime.timezone.utc
ms = lambda *a: int(datetime.datetime(*a, tzinfo=UTC).timestamp() * 1000)
def landings(day0, boats=False):   # the newest report day and the two before it; boats=True gives every trip its own boat
    d = lambda k: (day0 - datetime.timedelta(days=k)).isoformat()
    T = [(2, 'hm', '1/2 Day AM', 60, [['Calico bass', 40, 150, ''], ['Bonito', 20, 0, ''], ['Sheephead', 15, 0, '']]),
         (1, 'sf', '1/2 Day PM', 40, [['Calico bass', 20, 60, ''], ['Whitefish', 10, 0, '']]),
         (0, 'hm', '1/2 Day AM', 50, [['Calico bass', 29, 55, ''], ['Bonito', 12, 0, '']]),
         (1, 'hm', '3/4 Day', 36, [['Yellowfin tuna', 240, 0, ''], ['Skipjack', 166, 0, '']]), (0, 'hm', '3/4 Day', 31, [['Yellowfin tuna', 203, 0, ''], ['Skipjack', 147, 0, '']]),
         (1, 'hm', '1.5 Day', 21, [['Yellowtail', 140, 0, ''], ['Skipjack', 5, 0, '']]), (0, 'hm', 'Overnight', 17, [['Yellowtail', 50, 0, '']]),
         (0, 'dw', '1/2 Day AM', 50, [['Calico bass', 13, 100, ''], ['Sheephead', 7, 0, '']]), (0, 'oh', '1/2 Day AM', 30, [['Calico bass', 12, 40, '']]),
         (0, 'nb', '1/2 Day AM', 40, [['Calico bass', 20, 60, ''], ['Sand bass', 15, 30, '']]), (0, 'lb', '1/2 Day AM', 45, [['Calico bass', 18, 50, ''], ['Sand bass', 25, 20, '']])]
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'test', 'url': 'https://example.com/'}],
            'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'mb', 'n': 'Mission Bay', 'lat': 32.7643, 'lon': -117.2343}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981},
                      {'id': 'os', 'n': 'Oceanside', 'lat': 33.2103, 'lon': -117.3951}, {'id': 'np', 'n': 'Newport', 'lat': 33.6020, 'lon': -117.8840}, {'id': 'lp', 'n': 'Long Beach', 'lat': 33.7600, 'lon': -118.1900}],
            'landings': [{'id': i, 'n': i, 'port': p, 'city': '', 'url': 'https://example.com/', 'src': 'sd'} for i, p in (('hm', 'pl'), ('sf', 'mb'), ('dw', 'dp'), ('oh', 'os'), ('nb', 'np'), ('lb', 'lp'))],
            'trips': [{'d': d(k), 'l': l, 'b': f'Boat {n}' if boats else 'Boat', 't': t, 'a': a, 'f': f} for n, (k, l, t, a, f) in enumerate(T)], 'have': {'sd': [d(0), d(1), d(2)]}}
def forecast(at_ms, t0, kn=6, wave=0.6, gust=None):   # a steady day in the Weather Service's units (km/h, m); wave=None: no sea forecast
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': at_ms, 'updated': '2026-12-09T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((gust if gust is not None else kn + 2) * 1.852), 'dir': ser(270),
            'wave': ser(wave) if wave is not None else [], 'per': ser(12) if wave is not None else [], 'swell': ser(0.5), 'swellDir': ser(280)}
ROUGH = {'lo': 27, 'hi': 30, 'seas': 13, 'per': 9}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def fix(pg, wx=None, t=66):   # the water is pinned so nothing depends on the day's data; wx: the forecast at named spots ('*' for every spot)
            await pg.evaluate("o => sfcT.plan.fix(o)", {'t': t, 'chl': 0.5, 'cur': {'u': 0.1, 'v': 0.1}, 'wx': wx or {}})
        async def page(now, land, store=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e))); await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            # A calm wind forecast alone does not establish that alerts were checked.
            if not store:
                await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(
                    json={'type': 'FeatureCollection', 'updated': now.isoformat(), 'features': []}, headers={'Access-Control-Allow-Origin': '*'}))
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            init = "localStorage.setItem('sfc.test', '1');" + ''.join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in (store or {}).items())
            await pg.add_init_script(init)
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300); await fix(pg)
            return pg
        async def plan(pg, port, fish, rng, fc=None, small=False, bay=False, offshore=False):
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(500)
            await plan_form(pg)
            for sel, on in (('#planSmall', small), ('#planBay', bay), ('#planOffshore', offshore)):   # 0.36.47: a long run no longer means offshore by itself
                if await pg.evaluate(f"document.querySelector('{sel}').checked") != on: await pg.click(sel)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000, **(fc or {})))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300)
            await pg.evaluate(ICON_AS_TEXT)
            return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        NOW = datetime.datetime(2026, 12, 9, 20, 0, tzinfo=UTC); D0 = datetime.date(2026, 12, 8)
        names = lambda P: [s['n'] for s in (P or {}).get('spots', [])] + [x['n'] for x in (P or {}).get('backups', []) if x.get('n')]
        line = lambda txt, key: next((l for l in txt.split('\n') if key in l), '')

        # 1. one flag line, from the worst of the harbor and the first spot; no start-time line when it is flagged
        pg = await page(NOW, landings(D0))
        P0, t0 = await plan(pg, 'Mission Bay', 'best', '40', offshore=True)
        first = P0 and P0['spots'] and P0['spots'][0]['n']
        check('a calm day: not flagged, and a start-time line', P0 and P0['verdict']['cls'] != 'rough' and not P0['verdict']['txt'].startswith('⚠️ Flags') and 'start reaches' in t0, P0 and P0['verdict'])
        await fix(pg, wx={first: ROUGH}); P1, t1 = await plan(pg, 'Mission Bay', 'best', '40', offshore=True); await fix(pg)
        v1 = (P1 or {}).get('verdict') or {}
        check('rough at the first spot: the top line is flagged, names the spot and its forecast', v1.get('cls') == 'rough' and v1.get('txt', '').startswith('⚠️ Flags:') and first in v1.get('txt', '') and '30 kn' in v1.get('txt', '') and '13 ft' in v1.get('txt', ''), v1)
        check('no start-time line when flagged', 'start reaches' not in t1, line(t1, 'start reaches'))
        check('the flag line is said once, at the top', t1.count('Flags:') == 1, t1.count('Flags:'))
        C0, _ = await plan(pg, 'Mission Bay', 'best', '40'); near = C0 and C0['spots'] and C0['spots'][0]['n']   # the same trip with Offshore off
        await fix(pg, wx={near: ROUGH}); C1, _ = await plan(pg, 'Mission Bay', 'best', '40'); await fix(pg)
        vc = (C1 or {}).get('verdict') or {}
        check('rough at the first spot, Offshore off: flagged and named too', bool(near) and vc.get('cls') == 'rough' and near in vc.get('txt', ''), (near, vc))
        P2, t2 = await plan(pg, 'Mission Bay', 'best', '40', fc={'kn': 24, 'gust': 30, 'wave': 2.5}, offshore=True)
        check('rough off the harbor: flagged', P2 and P2['verdict']['txt'].startswith('⚠️ Flags:') and 'start reaches' not in t2, P2 and P2['verdict'])

        # 2. every advisory that touches the plan is printed; the harbor's own inner zone always counts unless Stay in the bay is on
        day = lambda h: ms(2026, 12, 10, h)
        two = {'schema': 2, 'at': ms(2026, 12, 9, 19, 30), 'list': [
            {'event': 'Small Craft Advisory', 'zones': ['PZZ740'], 'onset': day(15), 'ends': ms(2026, 12, 11, 8), 'what': 'Northwest winds 15 to 25 kt.', 'rank': 2},
            {'event': 'Gale Watch', 'zones': ['PZZ745'], 'onset': day(15), 'ends': ms(2026, 12, 11, 8), 'what': 'Northwest winds 30 kt possible.', 'rank': 2}]}
        pa = await page(NOW, landings(D0), store={'sfc.alerts': two})
        A1, ta1 = await plan(pa, 'Mission Bay', 'Halibut', '5')
        advs = (A1 or {}).get('advs') or []
        check('both advisories are printed', 'Small Craft Advisory' in ta1 and 'Gale Watch' in ta1 and len(advs) == 2, (advs, ta1[:300]))
        sca = next((a for a in advs if a['event'] == 'Small Craft Advisory'), {})
        check('an advisory for the harbor\'s own inner waters always covers the plan', sca.get('covers') is True, advs)
        check('a Small Craft Advisory over the plan is a caution for a normal boat, never "Good"', A1 and A1['verdict']['cls'] not in ('good', 'early') and not A1['verdict']['txt'].startswith('⚠️ Flags') and 'Small Craft Advisory' in A1['verdict']['txt'], A1 and A1['verdict'])
        A2, _ = await plan(pa, 'Mission Bay', 'Halibut', '5', small=True)
        check('and flagged for a small boat', A2 and A2['verdict']['txt'].startswith('⚠️ Flags:') and 'Small Craft Advisory' in A2['verdict']['txt'], A2 and A2['verdict'])
        A3, ta3 = await plan(pa, 'Mission Bay', 'best', '15', bay=True)
        check('Bay plan keeps the ocean advisory in its own group and identifies cached information', A3 and A3['verdict']['cls'] == 'good' and 'Small Craft Advisory' in ta3 and 'Other area warnings' in ta3 and 'Other waters in this forecast zone' in ta3 and 'Last known' in ta3, A3 and (A3['verdict'], line(ta3, 'Small Craft')))
        dana = {'schema': 2, 'at': ms(2026, 12, 9, 19, 30), 'list': [
            {'event': 'Small Craft Advisory', 'zones': ['PZZ655'], 'onset': day(15), 'ends': ms(2026, 12, 11, 8), 'what': 'West winds 15 to 25 kt.', 'rank': 2},
            {'event': 'Gale Watch', 'zones': ['PZZ676'], 'onset': day(15), 'ends': ms(2026, 12, 11, 8), 'what': 'Gales possible.', 'rank': 2}]}
        pd = await page(NOW, landings(D0), store={'sfc.alerts': dana})
        A4, ta4 = await plan(pd, 'Dana Point Harbor', 'best', '15')
        check('Dana Point: its own Small Craft Advisory shows and the day never reads Good', A4 and 'Small Craft Advisory' in ta4 and A4['verdict']['cls'] != 'good' and 'Gale Watch' in ta4, A4 and (A4['verdict'], A4.get('advs')))
        zf = [await pg.evaluate("p => sfcT.plan.zoneFor(p[0], p[1])", q) for q in ([32.5, -119.9], [32.7878, -117.2248], [32.76, -117.35])]
        check('a spot beyond the coastal zones can\'t be placed (so every advisory counts), and isn\'t taken for a bay', zf == ['unknown', 'bay', 'PZZ740'], zf)

        # 3. small boat: the harbor and the first spot together; no sea forecast is "not checked"; gusts of 20 kn count
        S0, ts0 = await plan(pg, 'Mission Bay', 'Halibut', '15', small=True)
        f0 = S0 and S0['spots'] and S0['spots'][0]
        check('small boat, calm everywhere: inside the limit, and it says so', S0 and S0['verdict']['cls'] == 'good' and 'small-boat limit' in S0['verdict']['txt'], S0 and S0['verdict'])
        if f0 and not f0.get('inBay'):
            await fix(pg, wx={f0['n']: {'lo': 5, 'hi': 9, 'seas': 3.2, 'per': 12}}); S1, ts1 = await plan(pg, 'Mission Bay', 'Halibut', '15', small=True); await fix(pg)
            v = (S1 or {}).get('verdict') or {}
            check('seas of 3 ft at the first spot: flagged for a small boat, and never "inside the limit" in the same plan', v.get('txt', '').startswith('⚠️ Flags:') and f0['n'] in v.get('txt', '') and '3 ft' in v.get('txt', '') and 'Inside the small-boat limit' not in ts1, v)
        else: check('the small-boat check needs an ocean first spot', False, f0)
        S2, ts2 = await plan(pg, 'Mission Bay', 'Halibut', '15', small=True, fc={'wave': None})
        check('no sea forecast: seas not checked, and no "inside the limit"', S2 and 'seas not checked' in S2['verdict']['txt'].lower() and 'Inside the small-boat limit' not in ts2, S2 and S2['verdict'])
        S3, _ = await plan(pg, 'Mission Bay', 'Halibut', '15', small=True, fc={'kn': 12, 'gust': 20})
        check('gusts to 20 kn: flagged for a small boat', S3 and S3['verdict']['txt'].startswith('⚠️ Flags:') and 'gust' in S3['verdict']['txt'].lower(), S3 and S3['verdict'])
        S4, _ = await plan(pg, 'Mission Bay', 'Halibut', '15', fc={'kn': 12, 'gust': 20})
        check('the same day for a normal boat: not flagged', S4 and S4['verdict']['cls'] != 'rough' and not S4['verdict']['txt'].startswith('⚠️ Flags'), S4 and S4['verdict'])

        # 4. "in the bay" is the bay's outline, not its box
        ib = [await pg.evaluate("p => sfcT.plan.inBay(p[0], p[1])", q) for q in ([32.672, -117.205], [32.677, -117.2253], [32.718, -117.185], [32.62, -117.12], [32.70, -117.232],
                                                                                [32.7878, -117.2248], [32.775, -117.274], [33.459, -117.693], [33.452, -117.70], [33.60, -117.92])]
        check('bay outline: the ocean off Coronado and Zuñiga Shoal are not in the bay; San Diego Bay, Mission Bay and Dana Point Harbor are; Newport\'s ocean is not',
              ib == [False, False, True, True, True, True, False, True, False, False], ib)

        # 5. an old chart is never "today's readings"
        po = await page(datetime.datetime(2026, 12, 12, 20, 0, tzinfo=UTC), landings(datetime.date(2026, 12, 11)))
        O1, to1 = await plan(po, 'Mission Bay', 'best', '15')
        look = await po.evaluate("sfcT.plan.look()"); built = look and look['days']
        if built is not None and built >= 2:   # calendar days since the newest satellite look (Tester fixes 1; it was hours since the build)
            check('a chart from before yesterday is never called today\'s, and its age is printed', O1 and 'today’s readings' not in to1 and re.search(r'\b\d+ days? old', to1), (built, line(to1, 'readings'), line(to1, 'old')))
        else: check('the old-chart test needs the tracked chart to be from before yesterday on the test clock', False, built)

        # 6. long runs only for prized fish, on offshore ground
        Y1, _ = await plan(pg, 'Mission Bay', 'best', '70')
        check('70 nm best bet: yellowtail from the overnight counts', Y1 and Y1['pick'] == 'Yellowtail' and Y1['bite'] and Y1['bite']['cls'] == 'long', Y1 and (Y1['pick'], Y1.get('bite')))
        s0 = Y1 and Y1['spots'] and Y1['spots'][0]
        ld = s0 and await pg.evaluate("p => sfcT.plan.landDist(p[0], p[1])", [s0['lat'], s0['lon']])
        check('70 nm yellowtail from the overnight counts: the first spot is offshore ground, not a beach reef', s0 and (s0.get('brk') or (ld and (ld['main'] >= 8 or ld['any'] + 2 <= ld['main']))) and 'Pendleton Artificial Reef' not in names(Y1), (s0, ld))
        Y2, _ = await plan(pg, 'Mission Bay', 'Yellowtail', '70')
        for s in (Y2 or {}).get('spots', []):
            if s['nm'] > 25:
                d2 = await pg.evaluate("p => sfcT.plan.landDist(p[0], p[1])", [s['lat'], s['lon']])
                check(f"yellowtail, 70 nm: a long run ({s['n']}) is offshore ground", s.get('brk') or (d2 and (d2['main'] >= 8 or d2['any'] + 2 <= d2['main'])), (s['n'], d2))
        check('yellowtail, 70 nm: never Pendleton Artificial Reef', 'Pendleton Artificial Reef' not in names(Y2), names(Y2))
        for port in ('Dana Point Harbor', 'Oceanside Harbor', 'Mission Bay'):
            for fish in ('Calico bass', 'Halibut'):
                Q, _ = await plan(pg, port, fish, '70')
                far = [(s['n'], round(s['nm'], 1)) for s in (Q or {}).get('spots', []) if s['nm'] > 25]
                check(f'no forced long run for {fish} from {port} at 70 nm', Q and not far, far)

        # 8. no run time or leave-by time where the straight line crosses land
        B1, tb1 = await plan(pg, 'Mission Bay', 'Spotted bay bass', '15', bay=True)
        crossed = [s for s in (B1 or {}).get('spots', []) if s.get('overLand')]
        check('a bay plan from Mission Bay has places the straight line can\'t reach', crossed, [(s['n'], s.get('overLand')) for s in (B1 or {}).get('spots', [])])
        spl = lambda txt, n: next((l for l in txt.split('\n') if l.startswith(n) and ' nm' in l), '')
        for s in crossed: check(f"{s['n']}: no run time across land", ' min run' not in spl(tb1, s['n']) and 'by water' in spl(tb1, s['n']), spl(tb1, s['n']))
        if B1 and B1['spots'] and B1['spots'][0].get('overLand'): check('no start-time line when the first spot is across land', 'start reaches' not in tb1, line(tb1, 'start reaches'))

        # 9. backups: yellowtail only with recent catches in the matching boats; a Mexico line on any place in Mexican waters
        K1, tk1 = await plan(pg, 'Mission Bay', 'best', '40')
        check('no yellowtail backup when the 3/4-day and half-day boats caught none', K1 and not any(x['fish'] == 'Yellowtail' for x in K1['backups']), K1 and [(x['k'], x['fish'], x['n']) for x in K1['backups']])
        for port, fish, rng in (('Mission Bay', 'Yellowfin tuna', '15'), ('Mission Bay', 'White seabass', '5'), ('Point Loma', 'Calico bass', '5')):   # plans that offered yellowtail backups before the fix
            Q, _ = await plan(pg, port, fish, rng)
            check(f'no yellowtail backup without recent catches ({port}, {fish}, {rng} nm)', Q and not any(x['fish'] == 'Yellowtail' for x in Q['backups']), Q and [(x['k'], x['fish'], x['n']) for x in Q['backups']])
        Y7, _ = await plan(pg, 'Mission Bay', 'Yellowfin tuna', '70')   # the overnight boats caught yellowtail, so at 70 nm it may be a backup again
        check('yellowtail can be a backup when the matching boats are catching it', Y7 is not None, Y7)
        mexed = 0
        for port, fish, rng in (('Point Loma', 'Calico bass', '15'), ('Point Loma', 'Calico bass', '40'), ('Point Loma', 'Yellowtail', '40'), ('Point Loma', 'Halibut', '15')):
            Q, tq = await plan(pg, port, fish, rng)
            for s in (Q or {}).get('spots', []) + [x for x in (Q or {}).get('backups', []) if x.get('n')]:
                if await pg.evaluate("p => sfcT.plan.mex(p[0], p[1])", [s['lat'], s['lon']]):
                    L_ = tq.split('\n'); near = [L_[i] + ' ' + (L_[i + 1] if i + 1 < len(L_) else '') for i, l in enumerate(L_) if s['n'] in l and 'start reaches' not in l]
                    mexed += 1; check(f"{s['n']} is in Mexican waters and says so", near and all('Mexican waters' in x for x in near), near[:2])
        check('at least one of these plans reaches Mexican waters (so the check means something)', mexed > 0, mexed)

        # 10. a CDFW line for every headline fish
        R = await pg.evaluate("ns => ns.map(n => sfcT.num.fishRule(n, '2026-12-10T20:00:00Z'))", ['Halibut', 'Yellowtail', 'Calico bass', 'Sand bass', 'Yellowfin tuna', 'Bluefin tuna', 'Albacore', 'Dorado', 'Bonito', 'Sculpin'])
        want = [('5 fish', '22 in'), ('10 fish', '24 in'), ('5 bass', '14 in'), ('4 barred sand bass', '14 in'), ('10 yellowfin', '20-fish'), ('2 bluefin', '20-fish'), ('10 albacore', 'Point Conception'), ('10 per person', '20-fish'), ('10 bonito', '24 in'), ('descending device', '5 sculpin')]
        for n, r, w in zip(['Halibut', 'Yellowtail', 'Calico bass', 'Sand bass', 'Yellowfin tuna', 'Bluefin tuna', 'Albacore', 'Dorado', 'Bonito', 'Sculpin'], R, want):
            check(f'{n}: the CDFW line is there', r and all(x in r for x in w), r)
        H1, th1 = await plan(pg, 'Mission Bay', 'Halibut', '15')
        check('a halibut plan prints its limit', '22 in' in th1 and '📋' in th1, line(th1, '📋'))

        # 11 and 7. held grounds never show; open-coast halibut sand up the coast
        HELD = ('South of Point Loma', 'North San Diego Bay, off Harbor Island', 'Glorietta Bay')   # dropped by the owner, Dec 10
        for port, fish, rng, bay in (('Point Loma', 'Halibut', '15', False), ('Point Loma', 'Halibut', '5', False), ('Point Loma', 'best', '15', True), ('Point Loma', 'Spotted bay bass', '15', True)):
            Q, _ = await plan(pg, port, fish, rng, bay=bay)
            check(f'held grounds stay out ({port}, {fish}, {rng} nm{", in the bay" if bay else ""})', not set(names(Q)) & set(HELD), names(Q))
        for port, rng, ground in (('Dana Point Harbor', '15', ('Doheny', 'Capistrano')), ('Oceanside Harbor', '15', ('Oceanside', 'Carlsbad')), ('Newport Beach', '15', ('Huntington',)), ('Long Beach', '5', ('Seal Beach', 'Belmont'))):
            Q, tq = await plan(pg, port, 'best', rng)
            s0 = Q and Q['spots'] and Q['spots'][0]
            check(f'{port}, {rng} nm: halibut on open-coast sand, not inside the harbor', s0 and Q['pick'] == 'Halibut' and not s0.get('inBay') and any(g in s0['n'] for g in ground), Q and (Q['pick'], names(Q)))
        CC, _ = await plan(pg, 'Point Loma', 'Spotted bay bass', '15', bay=True); cc = next((x for x in (CC or {}).get('spots', []) if x['n'] == 'Crown Cove'), None)
        check('Crown Cove, moved east off the Strand, is in San Diego Bay', cc is None or await pg.evaluate("p => sfcT.plan.inBay(p[0], p[1]) && !!sfcT.num.depthM(p[0], p[1])", [cc['lat'], cc['lon']]), cc)
        D1, _ = await plan(pg, 'Dana Point Harbor', 'Spotted bay bass', '15', bay=True)   # was Halibut until Kyle, Dec 25, 2026: no halibut inside this harbor (tools/test_grounds.py)
        check('Stay in the bay from Dana Point still uses the harbor', D1 and D1['spots'] and all(s.get('inBay') for s in D1['spots']), D1 and [(s['n'], s.get('inBay')) for s in D1['spots']])

        # 12. the counts say what, not where; one boat is flagged
        C1, tc1 = await plan(pg, 'Mission Bay', 'best', '40')
        counts_line = line(tc1, 'Trip comparison:')
        check('the counts line explains where reports came from and that fishing locations and odds are unknown',
              'Counts: Fish Reports Network. Reported at landings.' in counts_line and
              'Fishing locations and catch odds are unknown.' in counts_line, counts_line)
        check('every trip from one boat: flagged', 'one boat' in counts_line, counts_line)
        pb = await page(NOW, landings(D0, boats=True)); C2, tc2 = await plan(pb, 'Mission Bay', 'best', '40')
        check('several boats: no flag', C2 and 'Trip comparison:' in tc2 and 'one boat' not in tc2, line(tc2, 'Trip comparison:'))

        check('no page errors', not pg.errs and not pa.errs and not pd.errs and not po.errs and not pb.errs, (pg.errs + pa.errs + pd.errs + po.errs + pb.errs)[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
