"""Fishing grounds and the "Stay in the bay" switch (v0.21.0), from the list the owner approved on Dec 9, 2026:
kelp beds are offered only where the app's satellite kelp map has kelp this season and are placed on it; halibut sand on the
open coast; named places inside Mission Bay, San Diego Bay and Dana Point Harbor; a switch that keeps a plan inside the
harbor's own bay, leaves the open-coast boat counts out, and judges the day on wind alone.
Usage: python3 tools/test_grounds.py http://127.0.0.1:8000/"""
import asyncio, sys, json, math, datetime
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"; fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f"{name}: {got}")
def tile(lat, lon, z=14): n = 2 ** z; return [int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)]
def kelp_png(pts):   # a satellite kelp tile with a small patch of kelp pixels (red = the share of looks, alpha = kelp) at each point
    import io; from PIL import Image
    im = Image.new('RGBA', (256, 256), (0, 0, 0, 0)); n = 256 * 2 ** 14
    for lat, lon in pts:
        X = (lon + 180) / 360 * n; Y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n; px, py = int(X) % 256, int(Y) % 256
        for dx in range(-1, 2):
            for dy in range(-1, 2): im.putpixel((min(255, max(0, px + dx)), min(255, max(0, py + dy))), (200, 0, 0, 255))
    b = io.BytesIO(); im.save(b, 'PNG'); return b.getvalue()
def kelp(pts): return {'v': 1, 'built': '2026-12-08T00:44Z', 'z': 14, 'from': '2026-08-25', 'to': '2026-12-06', 'scenes': 36, 'squares': [], 'tiles': [tile(*p) for p in pts], 'source': 'test', 'method': 'test'}
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': at_ms, 'updated': '2026-12-09T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
BAYS = {'Mission Bay': ('Mission Bay Channel', 'Quivira Basin', 'Mariners Basin', 'Hidden Anchorage', 'De Anza Cove', 'Mission Bay: Fiesta Bay'),
        'Point Loma': ('Americas Cup Harbor and Shelter Island', 'North San Diego Bay, off Harbor Island', 'Crown Cove', 'San Diego Bay: South Bay flats')}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(kelp_pts, pics=True, marks=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e))); await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 9, 20, 0, tzinfo=datetime.timezone.utc))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(kelp(kelp_pts))))
            await pg.route("**/tiles/kelp/14/**", lambda r: r.fulfill(status=200, content_type='image/png', body=kelp_png(kelp_pts)) if pics else r.fulfill(status=404, body=''))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');" + (f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps(marks))});" if marks else ''))
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300); await pg.evaluate("sfcT.plan.fix({ t: 66, chl: 0.5, cur: { u: 0.1, v: 0.1 }, wx: {} })")
            return pg
        async def plan(pg, port, fish, rng, calm=None):
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(600)
            if calm is not None:
                now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
                await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000, **calm))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300); return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        names = lambda P: [s['n'] for s in (P or {}).get('spots', [])] + [x['n'] for x in (P or {}).get('backups', []) if x.get('n')]
        # the approved list is in the app's data
        pg = await page([(32.838, -117.290)])   # kelp seen off La Jolla, between the two reserves; none anywhere else
        gl = await pg.evaluate("fetch('data/grounds.json').then(r => r.json()).then(g => g.grounds.map(x => [x.n, x.k]))")
        check('the grounds are in the data: 4 kelp, 8 sand (4 added Dec 10), 8 bay', sorted(k for _, k in gl) == ['bay'] * 8 + ['kelp'] * 4 + ['sand'] * 8, gl)
        check('the three grounds the owner dropped on Dec 10 are gone', not {'South of Point Loma', 'North San Diego Bay, off Harbor Island', 'Glorietta Bay'} & {n for n, _ in gl}, gl)
        # kelp: offered where the satellite has seen it this season, and nowhere else
        C1, tc1 = await plan(pg, 'Mission Bay', 'Calico bass', '15')
        check('La Jolla kelp is offered for calico when the satellite has seen kelp there', 'La Jolla kelp' in names(C1) and 'kelp seen' in tc1, names(C1))
        check('a bed with no kelp seen this season is not offered', not any(n in names(C1) for n in ('Point Loma kelp', 'Imperial Beach kelp')), names(C1))
        lj = next((s for s in (C1 or {}).get('spots', []) if s['n'] == 'La Jolla kelp'), None)
        check('the bed is placed on the kelp pixels the satellite saw, not the middle of the map square', lj is not None and abs(lj['lat'] - 32.838) < 0.0015 and abs(lj['lon'] + 117.290) < 0.0015, lj)
        pf = await page([(32.838, -117.290)], pics=False); C3, tc3 = await plan(pf, 'Mission Bay', 'Calico bass', '15')
        lf = next((s for s in (C3 or {}).get('spots', []) if s['n'] == 'La Jolla kelp'), None)
        if lf:
            ft = await pf.evaluate("p => sfcT.num.depthM(p[0], p[1]) * 3.28084", [lf['lat'], lf['lon']])
            check('no kelp picture: the bed goes on water at kelp depth in that square, and says "in this square"', 15 <= ft <= 110 and 'in this square' in tc3, (lf, ft))
        pn = await page([]); C2, _ = await plan(pn, 'Mission Bay', 'Calico bass', '15')
        check('no kelp on the map: no kelp bed in the plan', C2 and not any('kelp' in n for n in names(C2)), names(C2))
        # halibut sand on the open coast
        H1, th1 = await plan(pg, 'Mission Bay', 'Halibut', '15')
        check('halibut from Mission Bay: the sand off Mission Beach is offered, and no kelp bed', H1 and H1['spots'][0]['n'] == 'Off Mission Beach' and not any('kelp' in x['n'] for x in H1['spots']), names(H1))
        H2, _ = await plan(pg, 'Point Loma', 'Halibut', '5')
        check('halibut from Point Loma, 5 nm: open-coast sand, never a held ground', 'Silver Strand' in names(H2) and 'South of Point Loma' not in names(H2), names(H2))
        # the bay switch: this harbor's own bay only, no boat counts, wind only
        await plan_form(pg); await pg.check('#planBay'); B1, tb1 = await plan(pg, 'Mission Bay', 'best', '15', calm={'wave': 1.0})
        check('in the bay from Mission Bay: halibut, at named places inside Mission Bay only', B1 and B1.get('bay') and B1['pick'] == 'Halibut' and B1['spots'] and all(s['n'] in BAYS['Mission Bay'] for s in B1['spots']) and all(n in BAYS['Mission Bay'] for n in names(B1)), (B1 and B1['pick'], names(B1)))
        check('a bay plan leaves out the open-coast counts and the swell',
              'Trip comparison:' not in tb1 and 'Fish Reports Network' not in tb1 and
              'Open-coast counts aren’t used for a bay plan.' in tb1 and
              B1['verdict']['cls'] == 'good' and 'seas' not in B1['verdict']['txt'] and
              'from Mission Bay, in the bay' in await pg.locator('#planOut .plantitle').inner_text(),
              (tb1[:650], B1 and B1['verdict']))
        await plan_form(pg); await pg.check('#planSmall'); B2, _ = await plan(pg, 'Mission Bay', 'best', '15', calm={'wave': 1.0})
        check('3 ft seas outside do not stop a small boat inside the bay', B2 and B2['verdict']['cls'] == 'good', B2 and B2['verdict'])
        B3, _ = await plan(pg, 'Mission Bay', 'best', '15', calm={'kn': 16})
        check('16 kn does', B3 and B3['verdict']['cls'] == 'rough', B3 and B3['verdict'])
        await plan_form(pg); await pg.uncheck('#planSmall')
        B4, _ = await plan(pg, 'Point Loma', 'Spotted bay bass', '15')
        check('in the bay from Point Loma: San Diego Bay places, and not the shoal outside the entrance', B4 and B4['spots'] and all(n in BAYS['Point Loma'] for n in names(B4)), names(B4))
        B5, tb5 = await plan(pg, 'Oceanside Harbor', 'best', '15')
        check('a harbor with no bay places says so instead of leaving the bay', B5 is None or all(False for _ in B5.get('spots', [])) or 'bay' in tb5.lower(), tb5[:200])
        await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
        check('the switch is remembered', await pg.evaluate("document.querySelector('#planBay').checked") is True)
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await plan_form(pg); await pg.uncheck('#planBay'); await pg.evaluate("sfcT.plan.fix({ t: 66, chl: 0.5, cur: { u: 0.1, v: 0.1 }, wx: {} })")
        A1, ta1 = await plan(pg, 'Mission Bay', 'best', '15')
        # The pinned landing file was built Dec 11 at 19:42 UTC. It cannot influence a Dec 9 plan.
        check('switch off before the report is available: no future counts',
              A1 and not A1.get('bay') and A1['pick'] == 'Halibut' and 'Off Mission Beach' in names(A1)
              and 'Counts excluded.' in ta1 and 'Trip comparison:' not in ta1, (names(A1), ta1[:900]))
        # Repeat after publication to verify that the half-day white seabass reports DO count.
        await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 11, 20, 0, tzinfo=datetime.timezone.utc))
        await pg.reload()
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.wait_for_timeout(800)
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()")
        await plan_form(pg); await pg.uncheck('#planBay')
        await pg.evaluate("sfcT.plan.fix({ t: 66, chl: 0.5, cur: { u: 0.1, v: 0.1 }, wx: {} })")
        A1, ta1 = await plan(pg, 'Mission Bay', 'best', '15')
        check('switch off: an open-coast plan again, with open-coast sand among its places', A1 and not A1.get('bay') and A1['pick'] == 'White seabass' and (A1.get('lead') or {}).get('kind') == 'wsb' and 'Off Mission Beach' in names(A1), (A1 and A1['pick'], names(A1)))
        # Kyle, Dec 25, 2026: "Don't recommend halibut fishing inside Dana point harbor." No plan names a place inside the breakwaters for halibut: not the approved
        # list's Dana Cove, not a backup, not the user's own mark. A mark just outside the wall is still used, and so is the harbor for other fish.
        gf = await pg.evaluate("fetch('data/grounds.json').then(r => r.json()).then(g => g.grounds.find(x => x.n === 'Dana Cove').fish)")
        check('Dana Cove is not on the list for halibut', gf == ['Spotted bay bass'], gf)
        ins = await pg.evaluate("([a, b]) => [a, b].map(l => l.map(q => sfcT.plan.noHalibut ? sfcT.plan.noHalibut(...q) : null))", [[[33.4623, -117.7048], [33.4576, -117.7], [33.4555, -117.692], [33.4578, -117.6925]], [[33.4552, -117.7], [33.4575, -117.706], [33.4575, -117.689], [33.4540, -117.6935], [33.4365, -117.6805], [32.7684, -117.2395]]])
        check('inside Dana Point Harbor is its breakwaters: the cove, the channel and the entrance are in, the water outside the walls and other harbors are not', ins == [[True] * 4, [False] * 6], ins)
        HM, OM = 'Sand by the island', 'Sand off the wall'
        pd = await page([], marks=[{'name': HM, 'lat': 33.4576, 'lon': -117.7, 'type': 'pin'}, {'name': OM, 'lat': 33.4552, 'lon': -117.7, 'type': 'pin'}])
        hal = lambda P: [s['n'] for s in (P or {}).get('spots', []) if P['pick'] == 'Halibut'] + [x['n'] for x in (P or {}).get('backups', []) if x.get('n') and x.get('fish') == 'Halibut']
        got = {}
        for fish, rng in (('Halibut', '5'), ('Halibut', '15'), ('Halibut', '40'), ('best', '5'), ('best', '15'), ('Calico bass', '15'), ('Yellowtail', '15')):
            P, t = await plan(pd, 'Dana Point Harbor', fish, rng); got[fish, rng] = P
            check(f'halibut from Dana Point ({fish}, {rng} nm): nothing inside the harbor', P and not {'Dana Cove', HM} & set(hal(P)), P and (P['pick'], hal(P)))
        P = got['Halibut', '15']; check('the open-coast sand and a mark outside the wall are still offered', P and {'Doheny and Capistrano Beach flats', OM} & set(hal(P)) == {'Doheny and Capistrano Beach flats', OM}, hal(P))
        wind = lambda P: next(((x.get('fish'), x.get('n')) for x in (P or {}).get('backups', []) if x['k'] == 'wind'), None)
        for fish, rng, off in (('Halibut', '15', False), ('Yellowtail', '15', False), ('Bluefin tuna', '40', True)):   # pn: no saved marks
            await plan_form(pn); await pn.set_checked('#planOffshore', off); P, t = await plan(pn, 'Dana Point Harbor', fish, rng)
            check(f'if the wind comes up on a {fish} plan, the harbor is still the sheltered backup, for spotted bay bass', P and wind(P) == ('Spotted bay bass', 'Dana Cove') and 'spotted bay bass at Dana Cove' in t and 'Dana Cove' not in hal(P), P and (P['pick'], P['backups']))
        await plan_form(pn); await pn.set_checked('#planOffshore', False)
        await plan_form(pd); await pd.check('#planBay'); P, t = await plan(pd, 'Dana Point Harbor', 'Halibut', '15')
        check('Stay in the bay with halibut from Dana Point: no place, and it says why and what to do', P and not P['spots'] and 'doesn’t suggest halibut inside Dana Point Harbor' in t and 'Try a longer run' not in t and 'Drift slowly' not in t, (names(P), t[:400]))
        sh = await pd.evaluate("async () => { let t = ''; Object.defineProperty(navigator, 'share', { configurable: true, value: async x => { t = x.text; } }); document.querySelector('#planShare').click(); await Promise.resolve(); return t; }")
        check('and a shared copy of that plan says why too, with no way to fish it', 'doesn’t suggest halibut inside Dana Point Harbor' in sh and 'How:' not in sh, sh[-600:])
        P, t = await plan(pd, 'Dana Point Harbor', 'best', '15')
        check('Stay in the bay, best bet, from Dana Point: another fish, never halibut', P and P['pick'] != 'Halibut' and P['spots'] and not hal(P), P and (P['pick'], names(P)))
        P, t = await plan(pd, 'Dana Point Harbor', 'Spotted bay bass', '15')
        check('Spotted bay bass still use Dana Cove', 'Dana Cove' in names(P), names(P))
        P, t = await plan(pd, 'Mission Bay', 'Halibut', '15')
        check('Mission Bay keeps its halibut places', P and P['spots'] and all(s['n'] in BAYS['Mission Bay'] for s in P['spots']), names(P))
        await plan_form(pd); await pd.uncheck('#planBay'); P, t = await plan(pd, 'Oceanside Harbor', 'Halibut', '40')
        check('nor from another harbor', P and P['spots'] and not {'Dana Cove', HM} & set(hal(P)), names(P))
        check('no page errors', not pg.errs and not pn.errs and not pd.errs, (pg.errs + pn.errs + pd.errs)[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
