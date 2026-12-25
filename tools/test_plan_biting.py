"""The Plan's Best bet (v0.19.0 and v0.20.0), as agreed with Kyle on Dec 9, 2026. v0.20.0: a prized fish headlines whenever the water suits it
(inside 15 nm halibut, unless yellowtail or white seabass look really good; past 15 nm yellowtail, tuna or dorado), each backup says why, a Small boat
switch, advisories judged by the Weather Service's zone shapes, and white seabass open all year. v0.19.0:
1. The pick comes from the counts of the landings near the harbor, last three days, for the trip length that matches the range
   (half-day boats inside 15 nm, 3/4-day and full-day boats to 40 nm, overnight and longer beyond). Counts beat the season table.
2. A closed fish is never picked, however many were counted. A fish the app doesn't know can be named alongside but can't be the pick.
3. When the counts can't help (old, none near the harbor), the plan says so and falls back to today's water.
   (Until Dec 12, 2026 a table of season months stood behind some of these picks. The owner removed it: "Yes, remove month rules". The counts and the water
   decide now, and warm water is no longer marked down for open-water fish. The checks that pinned the months say so where they changed; tools/test_plan_grounds.py.)
4. Backups are always a different place: the same fish if another spot suits it, otherwise halibut or yellowtail. One line each for
   wind, no bite, water off and no bait.
5. An advisory that covers the plan's water is said once, with the waters and the time in plain words, and the day never reads "Good".
    python3 -m http.server 8796 -d web &   then   python3 tools/test_plan_biting.py http://127.0.0.1:8796/"""
import asyncio, json, math, sys, datetime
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
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians(a[0])))
def landings(day0, half=None, stale=0):   # day0: the newest report day (a date); the three days before and including it
    d = lambda k: (day0 - datetime.timedelta(days=k + stale)).isoformat()
    half = half or [(2, 'hm', '1/2 Day AM', 60, [['Calico bass', 40, 150, ''], ['Bonito', 20, 0, ''], ['Sheephead', 15, 0, '']]),
                    (1, 'sf', '1/2 Day PM', 40, [['Calico bass', 20, 60, ''], ['Whitefish', 10, 0, ''], ['Sculpin', 23, 0, '']]),
                    (0, 'hm', '1/2 Day AM', 50, [['Calico bass', 29, 55, ''], ['Bonito', 12, 0, ''], ['Sheephead', 13, 0, '']])]
    rest = [(1, 'hm', '1/2 Day Twilight', 18, [['Lobster', 44, 0, '']]),
            (1, 'hm', '3/4 Day', 36, [['Yellowfin tuna', 240, 0, ''], ['Skipjack', 166, 0, '']]), (0, 'hm', '3/4 Day', 31, [['Yellowfin tuna', 203, 0, ''], ['Skipjack', 147, 0, '']]),
            (2, 'hm', '3/4 Day', 21, [['Skipjack', 38, 0, ''], ['Yellowfin tuna', 6, 0, '']]),
            (2, 'hm', 'Overnight', 17, [['Skipjack', 50, 0, ''], ['Yellowfin tuna', 50, 0, '']]), (1, 'hm', '1.5 Day', 21, [['Yellowtail', 140, 0, ''], ['Skipjack', 5, 0, ''], ['Yellowfin tuna', 1, 0, '']]),
            (0, 'dw', '1/2 Day AM', 50, [['Calico bass', 13, 100, ''], ['Whitefish', 7, 0, ''], ['Sheephead', 7, 0, '']]),
            (1, 'dw', '3/4 Day', 80, [['Calico bass', 22, 282, ''], ['Whitefish', 207, 0, ''], ['Sculpin', 140, 0, ''], ['Bluefin tuna', 1, 0, ''], ['Barracuda', 51, 0, '']]),
            (0, 'oh', '1/2 Day AM', 30, [['Calico bass', 12, 40, ''], ['Sculpin', 9, 0, '']])]
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/'}],
            'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'mb', 'n': 'Mission Bay', 'lat': 32.7643, 'lon': -117.2343}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981}, {'id': 'os', 'n': 'Oceanside', 'lat': 33.2103, 'lon': -117.3951}],
            'landings': [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'sf', 'n': 'Seaforth', 'port': 'mb', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'},
                         {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'oh', 'n': 'Oceanside landing', 'port': 'os', 'city': 'Oceanside', 'url': 'https://example.com/', 'src': 'sd'}],
            'trips': [{'d': d(k), 'l': l, 'b': 'Boat', 't': t, 'a': a, 'f': f} for k, l, t, a, f in half + rest], 'have': {'sd': [d(0), d(1), d(2)]}}
def forecast(at_ms, t0, kn=6, wave=0.6):   # a steady day in the Weather Service's units (km/h, m), hour by hour
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': at_ms, 'updated': '2026-12-09T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        FIX = "sfcT.plan.fix({ t: %s, chl: %s, cur: { u: %s, v: %s }, wx: {} })"   # the water is pinned so no check depends on the day's data: 66°F, green, a moving current
        fix = lambda pg, t=66, chl=0.5, u=0.1: pg.evaluate(FIX % (t, chl, u, u))
        async def page(now, land, store=None, bait=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))   # no kelp on the map, so no kelp beds: tools/test_grounds.py covers them
            # This fixture has no kelp tiles. Give the inshore yellowtail checks one synthetic
            # coastal structure instead of relying on the offshore 9 Mile Bank.
            async def coast(route):
                res = await route.fetch()
                data = await res.json()
                data['spots'].append(dict(id='testrock', n='Fixture rock', s='Fixture', lat=32.775, lon=-117.274, dep='70 ft'))
                await route.fulfill(response=res, json=data)
            await pg.route("**/data/spots.json*", coast)
            if bait is not None: await pg.route("**/data/bait.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(bait)))
            if land is not None: await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            init = "localStorage.setItem('sfc.test', '1');" + ''.join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in (store or {}).items())
            await pg.add_init_script(init)
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300); await fix(pg)
            return pg
        async def plan(pg, port, fish, rng, calm=False, offshore=False):
            await pg.evaluate("v => document.querySelector('#planOffshore').checked = v", offshore)
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(600)
            if calm:
                now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
                await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000, **(calm if isinstance(calm, dict) else {})))])
            n0 = await pg.evaluate("sfcT.plan.stamp ? sfcT.plan.stamp() : -1")
            await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300)
            await pg.evaluate(ICON_AS_TEXT)
            return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        NOW = datetime.datetime(2026, 12, 9, 20, 0, tzinfo=UTC); D0 = datetime.date(2026, 12, 8)

        # 1. the counts pick the fish, by trip length; December is outside every one of these fishes' season months in the old table
        pg = await page(NOW, landings(D0))
        P, txt = await plan(pg, 'Mission Bay', 'best', '15')
        check('half day: halibut leads (Kyle, Dec 9), with the half-day boats\' counts beside it', P and P['pick'] == 'Halibut' and (P.get('lead') or {}).get('kind') == 'halibut' and P.get('bite') and P['bite']['cls'] == 'half' and P['bite']['anglers'] == 150, P and (P['pick'], P.get('lead'), P.get('bite')))
        check('half day: it says why halibut, and what yellowtail lacks today', 'Why halibut' in txt and 'recent catches' in txt and 'blue-green' in txt and 'moving current' not in txt, txt[:900])
        check('half day: the fish the boats are catching are offered next, never a closed one', P and P['alts'][:1] == ['Calico bass'], P and P['alts'])
        check('halibut ground only, and only in this harbor\'s own bay (the run to another bay crosses land)', P and P['spots'] and all(s.get('ground') for s in P['spots']) and not any('San Diego Bay' in s['n'] for s in P['spots']), P and [(s['n'], s.get('ground')) for s in P['spots']])
        Pl, _ = await plan(pg, 'Point Loma', 'best', '15')
        check('Point Loma: halibut in San Diego Bay, not across the point in Mission Bay', Pl and Pl['pick'] == 'Halibut' and Pl['spots'] and not any('Mission Bay' in s['n'] for s in Pl['spots']), Pl and (Pl['pick'], [s['n'] for s in Pl['spots']]))
        bkf = [x['fish'] for x in P['backups'] if x.get('lat') is not None] if P else []
        check('halibut plan: the backups are more halibut ground first, then bass or sheephead, never yellowtail', bkf and all(f in ('Halibut', 'Calico bass', 'Sand bass', 'Sheephead') for f in bkf), bkf)
        moon = [l for l in txt.split('\n') if '🌙' in l]   # Dec 10, 2026 is a day after the new moon
        check('near the new moon the halibut plan says the bigger tides help', len(moon) == 1 and 'new moon' in moon[0] and 'halibut' in moon[0].lower(), moon)
        await fix(pg, t=73); Ph, th = await plan(pg, 'Mission Bay', 'best', '15'); await fix(pg)   # Kyle: halibut bite fine in the low to mid 70s
        check('73°F is in the halibut range', Ph and Ph['pick'] == 'Halibut' and 'right in its range' in th and 'warmer than ideal' not in th, th[:700])
        wl = next((l for l in txt.split('\n') if 'If the wind comes up' in l), '')
        check('the first spot is open-coast sand, and the wind backup is inside the bay', P and P['spots'][0]['n'] == 'Off Mission Beach' and 'inside the bay' in wl, (P and P['spots'][0]['n'], wl))
        check('half day: the plan shows the counts and credits them', all(s in txt for s in ('150 anglers', 'no halibut in the counts', 'calico bass 89 (265 released)', 'Fish Reports Network')) and 'Lobster' not in txt, txt[:600])
        P2, txt2 = await plan(pg, 'Mission Bay', 'best', '40', offshore=True)
        check('full day: yellowfin, with skipjack named alongside', P2 and P2['pick'] == 'Yellowfin tuna' and P2['bite']['cls'] == 'mid' and (P2.get('with') or '').lower() == 'skipjack' and 'with skipjack' in txt2.lower() and '449 yellowfin' in txt2, P2 and (P2['pick'], P2.get('with'), txt2[:200]))
        P3, txt3 = await plan(pg, 'Mission Bay', 'best', '70', offshore=True)
        check('offshore: from the overnight boats', P3 and P3['pick'] == 'Yellowtail' and P3['bite']['cls'] == 'long' and P3['bite']['anglers'] == 38, P3 and (P3['pick'], P3.get('bite')))
        P4, txt4 = await plan(pg, 'Dana Point Harbor', 'best', '15')
        check('another harbor uses its own landing', P4 and P4['pick'] == 'Halibut' and P4['bite']['anglers'] == 50 and 'calico bass 13 (100 released)' in txt4, P4 and (P4['pick'], P4.get('lead'), P4.get('bite'), txt4[:300]))
        P4o, txt4o = await plan(pg, 'Oceanside Harbor', 'best', '15')   # the app has no halibut ground off Oceanside
        check('Oceanside: halibut leads on the open-coast sand added Dec 10, with its own landing\'s counts beside it', P4o and P4o['pick'] == 'Halibut' and P4o['spots'] and P4o['spots'][0]['n'] == 'Oceanside and Carlsbad flats' and P4o['bite']['anglers'] == 30 and 'calico bass 12 (40 released)' in txt4o, P4o and (P4o['pick'], [x['n'] for x in P4o['spots']], P4o.get('bite'), txt4o[:300]))
        # Kyle, Dec 9: a released fish counts half. Dana Point's 3/4-day boats kept 22 calico, released 282 and kept 207 whitefish: whitefish is the pick,
        # the line still gives the real numbers, and a deep-rock fish isn't "paired" with anything ("with" is for fish that school together)
        await fix(pg, t=70); P5, txt5 = await plan(pg, 'Dana Point Harbor', 'best', '40'); await fix(pg)   # one bluefin in the counts is not a bite, and at 70°F the water alone doesn't carry it: the counts decide
        P6, txt6 = await plan(pg, 'Dana Point Harbor', 'best', '40')   # at 66°F bluefin used to lead here as "in season" with its water in range. No month rules (Kyle, Dec 12, 2026): one bluefin in three days is not a bite, so the counts decide at 66°F as at 70°F
        check('past 15 nm a prized fish leads only with 5 or more in the counts: one bluefin is not a bite, and what the boats are catching leads', P6 and P6['pick'] == 'Whitefish' and not P6.get('lead') and not P6.get('with') and '207 whitefish' in txt6 and 'in season' not in txt6, P6 and (P6['pick'], P6.get('lead'), txt6[:400]))
        check('released fish count half: whitefish over mostly-released calico', P5 and P5['pick'] == 'Whitefish' and not P5.get('with') and '207 whitefish' in txt5 and 'calico bass 22 (282 released)' in txt5, P5 and (P5['pick'], P5.get('with'), txt5[:420]))
        fl = await pg.evaluate("sfcT.num.fish()"); rs = await pg.evaluate("[sfcT.num.fishRule('Sculpin', '2026-12-10T20:00:00Z'), sfcT.num.fishRule('Sculpin', '2027-02-10T20:00:00Z'), sfcT.num.fishRule('Skipjack', '2026-12-10T20:00:00Z')]")
        check('sculpin and skipjack are in the fish list, with CDFW\'s rules', 'Sculpin' in fl and 'Skipjack' in fl and rs[0] and '5 sculpin' in rs[0] and 'no size limit' in rs[0] and 'all depths' in rs[0] and '2027' not in rs[0] and 'check CDFW' in rs[1] and rs[2] and 'no limit' in rs[2].lower(), rs)
        Ps, txts = await plan(pg, 'Mission Bay', 'Sculpin', '15'); Pk, txtk = await plan(pg, 'Point Loma', 'Skipjack', '40')
        check('sculpin can be planned: counts, a place, how to fish it', Ps and Ps['pick'] == 'Sculpin' and len(Ps['spots']) > 0 and '23 sculpin' in txts and 'How to fish it' in txts and 'squid' in txts.lower(), txts[:300])
        check('skipjack can be planned, offshore only', Pk and Pk['pick'] == 'Skipjack' and len(Pk['spots']) > 0 and '351 skipjack' in txtk and not await pg.evaluate("sfcT.plan.fits('Skipjack', 32.70, -117.26, 'Point Loma kelp')"), txtk[:300])
        far = [s for s in (P3 or {}).get('spots', []) if s['nm'] >= 25]
        check('offshore: counts from overnight boats put a long run first, when there is one', P3 and (not far or P3['spots'][0]['nm'] >= 25), P3 and [(s['n'], round(s['nm'], 1)) for s in P3['spots']])
        Pc, txtc = await plan(pg, 'Mission Bay', 'Sheephead', '15')
        check('a fish you pick yourself still shows what the boats did with it', Pc and Pc['pick'] == 'Sheephead' and '28 sheephead' in txtc, txtc[:400])

        Py, txty = await plan(pg, 'Point Loma', 'Yellowtail', '40')   # open-water fish are never sent into a bay, as a spot or as a backup ("Fiesta Island" is not an island)
        check('yellowtail: no spot inside a bay', Py and not any('Bay' in x['n'] for x in Py['spots']), Py and [x['n'] for x in Py['spots']])
        fit = lambda *z: pg.evaluate("a => sfcT.plan.fits(...a)", list(z)); fiesta = 'Mission Bay: Fiesta Bay Grass flats and channel edges around Fiesta Island: spotted bay bass, halibut and the odd bonefish.'
        check('the place rule: yellowtail and white seabass stay out of the bays; halibut and bay bass belong there', not await fit('Yellowtail', 32.783, -117.222, fiesta) and not await fit('White seabass', 32.62, -117.12, 'San Diego Bay: South Bay flats kelp') and await fit('Halibut', 32.783, -117.222, fiesta) and await fit('Spotted bay bass', 32.783, -117.222, fiesta) and await fit('Yellowtail', 32.70, -117.30, 'Point Loma kelp'))
        # 4. backups: a different place every time; the same fish, or halibut or yellowtail
        for name, Q in (('half day', P), ('full day', P2), ('offshore', P3), ('Dana Point', P4), ('Dana Point full day', P5), ('your own pick', Pc), ('yellowtail', Py)):
            if not Q: continue
            bk = Q.get('backups') or []; main = Q['spots'][0]
            check(f'{name}: backups for wind, no bite, water off and no bait', sorted(x['k'] for x in bk) == ['bait', 'bite', 'water', 'wind'], [x['k'] for x in bk])
            for x in bk:
                if x.get('lat') is None: continue   # a line with no place to offer says so in words
                check(f"{name}: the {x['k']} backup is a different place from the first spot", nm((x['lat'], x['lon']), (main['lat'], main['lon'])) >= 1, (x['n'], main['n']))
                ok = {Q['pick']} | ({'Calico bass', 'Sand bass', 'Sheephead'} if Q['pick'] == 'Halibut' else {'Halibut', 'Yellowtail'})   # Kyle, Dec 9: on a halibut plan the backup is bass or sheephead, not yellowtail
                if x['k'] == 'wind' and Q['departure'] == 'Dana Point Harbor' and x['n'] == 'Dana Cove': ok = {'Spotted bay bass'}   # Kyle, Dec 25: never halibut inside that harbor, so its sheltered backup is bay bass
                check(f"{name}: the {x['k']} backup is the same fish, or the right other fish", x['fish'] in ok, x['fish'])
                check(f"{name}: no open-water fish sent into a bay ({x['k']})", not (x['fish'] in ('Yellowtail', 'Yellowfin tuna') and 'Bay' in x['n']), (x['fish'], x['n']))
                for y in bk:   # and never the same place twice, whatever the fish
                    if y is not x and y.get('lat') is not None: check(f"{name}: the {x['k']} and {y['k']} backups are different places", nm((x['lat'], x['lon']), (y['lat'], y['lon'])) >= 1, (x['n'], y['n']))
        check('the backups are on the page', all(s in txt for s in ('If the wind comes up', 'won’t bite', 'If the water is off', 'no bait')), txt[-900:])

        # 2. closed fish are never picked: mid-January, rockfish and sheephead are closed to boats
        J = datetime.datetime(2027, 1, 15, 20, 0, tzinfo=UTC)
        pj = await page(J, landings(datetime.date(2027, 1, 14), half=[(0, 'hm', '1/2 Day AM', 60, [['Rockfish', 500, 0, ''], ['Sheephead', 90, 0, ''], ['Calico bass', 30, 50, ''], ['Giant sea bass', 0, 9, '']]),
                                                                    (0, 'hm', '3/4 Day', 40, [['Rockfish', 900, 0, ''], ['Whitefish', 100, 0, '']])]))
        Pj, txtj = await plan(pj, 'Mission Bay', 'best', '15')
        check('a closed fish is never a backup either (sheephead in January)', Pj and not any(x['fish'] == 'Sheephead' for x in Pj['backups']), Pj and [x['fish'] for x in Pj['backups']])
        check('closed fish are never offered, however many were counted', Pj and Pj['pick'] == 'Halibut' and Pj['alts'][:1] == ['Calico bass'] and not {'Rockfish', 'Sheephead'} & set(Pj['alts']), Pj and (Pj['pick'], Pj['alts']))
        await fix(pj, t=60); Pj2, _ = await plan(pj, 'Mission Bay', 'best', '40', offshore=True); await fix(pj)   # the counts decide: 900 rockfish top them, and rockfish are closed. (60°F, too cold for yellowfin to lead as a prized fish. It was 80°F until Dec 12, 2026: warm water no longer counts against open-water fish)
        check('closed fish are never the pick when the counts decide', Pj2 and Pj2['pick'] == 'Yellowfin tuna' and not Pj2.get('lead'), Pj2 and (Pj2['pick'], Pj2.get('lead')))

        # 3. counts that can't help: a week old, or no landing near the harbor
        ps = await page(NOW, landings(D0, stale=8)); Ps, txts = await plan(ps, 'Mission Bay', 'best', '15')
        check('week-old counts are not used, and the plan says so', Ps and not Ps.get('bite') and 'counts' in txts.lower() and 'calico' not in (Ps['pick'] or '').lower(), Ps and (Ps['pick'], txts[:300]))
        Pn, txtn = await plan(pg, 'Santa Barbara', 'best', '15')
        check('no landing near the harbor: the plan says so', Pn and not Pn.get('bite') and 'no recent counts' in txtn.lower(), txtn[:300])
        check('no page errors', not pg.errs and not pj.errs and not ps.errs, (pg.errs + pj.errs + ps.errs)[:2])

        # 6. the headline fish (Kyle, Dec 9): inside 15 nm yellowtail leads only when everything lines up, white seabass when the boats are catching them (Dec 12: no months), halibut otherwise
        for finished in (pg, pj, ps): await finished.context.close()
        py = await page(NOW, landings(D0, half=[(1, 'sf', '1/2 Day PM', 40, [['Calico bass', 20, 60, ''], ['Yellowtail', 12, 0, '']]), (0, 'hm', '1/2 Day AM', 50, [['Calico bass', 29, 55, '']])]))
        await fix(py, chl=0.2); Y1, ty1 = await plan(py, 'Mission Bay', 'best', '15')
        check('yellowtail leads inshore with recent catches, a moving current, water in its range and blue-green water', Y1 and Y1['pick'] == 'Yellowtail' and Y1['lead']['kind'] == 'yellowtail' and 'Why yellowtail' in ty1 and 'Half-day trips reported 12 yellowtail' in ty1 and 'Dec 7–8' in ty1, Y1 and (Y1['pick'], Y1.get('lead')))
        for name, kw, miss in (('green water', dict(chl=0.5), 'blue-green'), ('a slack current', dict(chl=0.2, u=0), 'moving current'), ('water below its range', dict(chl=0.2, t=58), 'water in its range')):   # (it was 75°F until Dec 12, 2026: yellowtail water has a lower bound only now)
            await fix(py, **kw); Yx, tyx = await plan(py, 'Mission Bay', 'best', '15')
            check(f'yellowtail does not lead with {name}: halibut does, and the plan names what was missing', Yx and Yx['pick'] == 'Halibut' and miss in tyx and 'recent catches' not in tyx, Yx and (Yx['pick'], Yx.get('lead')))
        await fix(py, chl=0.2, t=75); Yw, tyw = await plan(py, 'Mission Bay', 'best', '15')
        check('yellowtail still leads at 75°F: warm water is not marked down (Kyle, Dec 12, 2026)', Yw and Yw['pick'] == 'Yellowtail' and Yw['lead']['kind'] == 'yellowtail' and 'warmer' not in tyw, Yw and (Yw['pick'], Yw.get('lead')))
        await fix(py)
        A27 = datetime.datetime(2027, 4, 20, 20, 0, tzinfo=UTC)
        squid = {'built': '2027-04-20T15:00:00+00:00', 'source': 'test', 'url': 'https://example.com/', 'phone': '(619) 555-0100', 'insta': 'https://example.com/', 'note': 'test', 'barges': [{'id': 'mb', 'name': 'Mission Bay bait barge', 'port': 'Mission Bay', 'lat': 32.765, 'lon': -117.236, 'bait': ['Live Squid', '4-6 inch Sardine'], 'asof': '4/20 - 8:00a', 'asofIso': '2027-04-20T08:00:00-07:00'}]}
        pw = await page(A27, landings(datetime.date(2027, 4, 19), half=[(0, 'hm', '1/2 Day AM', 50, [['White seabass', 8, 0, ''], ['Calico bass', 29, 55, '']])]), bait=squid); W1, tw1 = await plan(pw, 'Point Loma', 'best', '15')   # its ground in range is the Coronado Islands: the app has no kelp beds yet
        W0, tw0 = await plan(pw, 'Mission Bay', 'best', '15')
        check('no white seabass ground in range: halibut leads, and the plan says why', W0 and W0['pick'] == 'Halibut' and 'no white seabass spots in range' in tw0, W0 and (W0['pick'], W0.get('lead')))
        # (until Dec 12, 2026 this was "white seabass leads inshore from March to July", with none in the counts. No month rules now: they lead when the boats are catching them)
        check('white seabass leads inshore when the boats caught 5 or more, and squid at the barge is noted as a good sign', W1 and W1['pick'] == 'White seabass' and W1['lead']['kind'] == 'wsb' and 'Why white seabass' in tw1 and 'Half-day trips reported 8 white seabass' in tw1 and 'Apr 19' in tw1 and 'good sign' in tw1 and 'March' not in tw1, W1 and (W1['pick'], W1.get('lead'), tw1[:500]))
        rw = await pw.evaluate("[sfcT.num.fishRule('White seabass', '2027-04-20T20:00:00Z'), sfcT.num.fishRule('White seabass', '2026-12-10T20:00:00Z'), sfcT.num.fishClosed('White seabass', '2027-04-20T20:00:00Z'), sfcT.num.fishRule('White seabass', '2027-03-14T20:00:00Z'), sfcT.num.fishRule('White seabass', '2027-03-15T20:00:00Z'), sfcT.num.fishRule('White seabass', '2027-06-15T20:00:00Z'), sfcT.num.fishRule('White seabass', '2027-06-16T20:00:00Z')]")
        check('white seabass is open all year: 1 fish Mar 15 to Jun 15, 3 the rest (CDFW, checked Dec 9, 2026)', rw[2] is False and all(x and '28 in' in x and 'closed' not in x.lower() for x in (rw[0], rw[1])) and [x.startswith('CDFW: 1 white seabass') for x in (rw[0], rw[1], rw[3], rw[4], rw[5], rw[6])] == [True, False, False, True, True, False] and rw[1].startswith('CDFW: 3 white seabass'), rw[:2])
        check('the spring plan shows the one-fish rule', 'CDFW: 1 white seabass' in tw1, tw1[-500:])
        # skipjack never leads, even when it tops the counts: the tuna leads and skipjack is named with it; and it never wins on counts alone
        # The 600-fish boat and the 147-fish boat are distinct sailings on the same day.
        skipjack = landings(D0, half=[(0, 'hm', '3/4 Day', 20, [['Skipjack', 600, 0, '']])])
        skipjack['trips'][0]['b'] = 'Second vessel'
        pk = await page(NOW, skipjack); K1, tk1 = await plan(pk, 'Mission Bay', 'best', '40', offshore=True)
        check('skipjack tops the counts: yellowfin still leads, with skipjack', K1 and K1['pick'] == 'Yellowfin tuna' and (K1.get('with') or '').lower() == 'skipjack' and 'skipjack 951' in tk1, K1 and (K1['pick'], K1.get('with'), tk1[:300]))
        await fix(pk, t=80); K2, _ = await plan(pk, 'Mission Bay', 'best', '40', offshore=True); await fix(pk)
        check('skipjack is never the pick on counts alone', K2 and K2['pick'] == 'Yellowfin tuna', K2 and K2['pick'])
        # One trip copied twice must not cross either the five-fish or ten-angler threshold.
        one = (0, 'sf', '1/2 Day AM', 5, [['Yellowtail', 3, 0, '']])
        for label, second, total in [('copy', one, 0), ('conflict', (*one[:4], [['Yellowtail', 4, 0, '']]), 0),
                                     ('separate', (0, 'sf', '1/2 Day PM', *one[3:]), 10)]:
            paired = await page(NOW, landings(D0, half=[one, second]))
            await fix(paired, chl=0.2)
            pick, shown = await plan(paired, 'Mission Bay', 'best', '15')
            check('sailing identity ' + label, pick and (pick.get('bite') or {}).get('anglers', 0) == total
                  and (pick['pick'] == 'Yellowtail') == bool(total)
                  and (label != 'conflict' or 'They were excluded.' in shown) and not paired.errs, shown[:300])
            await paired.context.close()
        # 7. a backup says why, in a few words
        lines = {k: next((l for l in txt2.split('\n') if key in l), '') for k, key in (('wind', 'If the wind comes up'), ('bite', 'won’t bite'), ('water', 'If the water is off'))}
        wb = next((x for x in (P2 or {}).get('backups', []) if x['k'] == 'wind'), {})
        check('offshore plan: the wind backup is halibut inside the bay, and says so', wb.get('fish') == 'Halibut' and 'inside the bay' in lines['wind'], (wb, lines['wind']))
        why = {'wind': ('closer in', 'inside the bay'), 'bite': ('next-best', 'different fish'), 'water': ('different water',)}; placed = [x for x in (P2 or {}).get('backups', []) if x['k'] in why and x.get('lat') is not None]
        check('the full-day plan has at least two backups with a place', len(placed) >= 2, [x['k'] for x in placed])
        for x in placed: check(f"the {x['k']} backup says why", any(w in lines[x['k']] for w in why[x['k']]), lines[x['k']])
        # 8. the small-boat switch: flagged at 15 kn of wind or 3 ft of sea; off, the same day reads as it did
        pb = await page(NOW, landings(D0))
        S0, _ = await plan(pb, 'Mission Bay', 'best', '15', calm={'kn': 16}); await plan_form(pb); await pb.check('#planSmall'); S1, ts1 = await plan(pb, 'Mission Bay', 'best', '15', calm={'kn': 16})
        check('16 kn: not flagged for most boats, flagged over the small-boat limit', S0 and S0['verdict']['cls'] != 'rough' and S1 and S1['verdict']['cls'] == 'rough' and 'small-boat limit' in S1['verdict']['txt'].lower() and '15 kn' in S1['verdict']['txt'], (S0 and S0['verdict'], S1 and S1['verdict']))
        S2, _ = await plan(pb, 'Mission Bay', 'best', '15', calm={'wave': 1.0}); S3, _ = await plan(pb, 'Mission Bay', 'best', '15', calm=True)
        check('3 ft seas: flagged over the small-boat limit; 6 kn and 2 ft: not flagged', S2 and S2['verdict']['cls'] == 'rough' and 'small-boat limit' in S2['verdict']['txt'].lower() and S3 and S3['verdict']['cls'] == 'good', (S2 and S2['verdict'], S3 and S3['verdict']))
        await pb.reload(); await pb.wait_for_selector("body[data-ready='1']", timeout=60000); await pb.wait_for_timeout(800)
        check('the switch is remembered', await pb.evaluate("document.querySelector('#planSmall').checked") is True)
        await pb.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await plan_form(pb); await pb.uncheck('#planSmall'); await fix(pb); S4, _ = await plan(pb, 'Mission Bay', 'best', '15', calm={'wave': 1.0})
        check('switch off: 3 ft seas read as they did', S4 and S4['verdict']['cls'] == 'good', S4 and S4['verdict'])
        check('no page errors (headline, backups, small boat)', not py.errs and not pw.errs and not pk.errs and not pb.errs, (py.errs + pw.errs + pk.errs + pb.errs)[:2])

        # 9. the moon, as advice only: first quarter Dec 17, 2026, full moon Dec 24
        for finished in (py, pw, pk, pb): await finished.context.close()
        pm = await page(datetime.datetime(2026, 12, 16, 20, 0, tzinfo=UTC), landings(D0)); M1, tm1 = await plan(pm, 'Mission Bay', 'best', '15')
        check('at the quarter moon the halibut plan gives no moon advice', M1 and M1['pick'] == 'Halibut' and '🌙' not in tm1, [l for l in tm1.split('\n') if 'oon' in l])
        await pm.clock.set_fixed_time(datetime.datetime(2026, 12, 23, 20, 0, tzinfo=UTC)); M2, tm2 = await plan(pm, 'Mission Bay', 'best', '15'); M3, tm3 = await plan(pm, 'Mission Bay', 'Bluefin tuna', '40'); M4, tm4 = await plan(pm, 'Mission Bay', 'Yellowtail', '40')
        m2 = [l for l in tm2.split('\n') if '🌙' in l]; m3 = [l for l in tm3.split('\n') if '🌙' in l]
        check('at the full moon: halibut get the bigger-tides line, bluefin the night-bite line, yellowtail nothing', len(m2) == 1 and 'full moon' in m2[0] and len(m3) == 1 and 'night' in m3[0] and 'by day' in m3[0] and M4 and '🌙' not in tm4 and M2['pick'] == 'Halibut', (m2, m3))
        check('no page errors (moon)', not pm.errs, pm.errs[:2])

        # 5. an advisory for the waters 10 to 60 nm out, 7 AM Thursday to midnight Thursday night
        ms = lambda *a: int(datetime.datetime(*a, tzinfo=UTC).timestamp() * 1000)
        await pm.context.close()
        adv = {'schema': 2, 'at': ms(2026, 12, 9, 19, 30), 'list': [{'event': 'Small Craft Advisory', 'zones': ['PZZ745'], 'onset': ms(2026, 12, 10, 15), 'ends': ms(2026, 12, 11, 8), 'what': 'Northwest winds with gusts up to 25 kt and steep seas 7 to 11 ft expected.', 'rank': 2}]}
        pa = await page(NOW, landings(D0), store={'sfc.alerts': adv})
        A, txta = await plan(pa, 'Mission Bay', 'best', '40', calm=True, offshore=True)
        check('offshore plan under an advisory: never reads Good, and the forecast is the fresh one', A and A['adv'] and A['adv']['covers'] and A['verdict']['cls'] not in ('good', 'early') and 'saved' not in A['verdict']['txt'] and 'Off the harbor' in A['verdict']['txt'], A and (A.get('adv'), A.get('verdict')))
        check('the advisory\'s details are said once (the top line names it too), with its waters and its end in plain words', txta.count('Last known · Not rechecked · Small Craft Advisory ·') == 1 and '10 to 60 nm' in txta and 'Thu, Dec 10, 7:00 AM · Scheduled to end Fri, Dec 11, 12:00 AM PT' in txta and 'Exact route not checked' in txta, txta[:500])
        Bq, txtb = await plan(pa, 'Mission Bay', 'best', '15', calm=True)
        check('inshore: calm weather cannot dismiss an offshore advisory when the route is unknown', Bq and Bq['adv'] and not Bq['adv']['covers'] and Bq['verdict']['cls'] == 'good' and txtb.count('Small Craft Advisory') == 1 and 'possible warnings' in txtb.lower() and 'May apply · Small Craft Advisory' in txtb and '10 to 60 nm' in txtb and 'Route could not be checked' in txtb and 'Weather check incomplete' in txtb, [l for l in txtb.splitlines() if any(k in l.lower() for k in ('advisory', 'warning', 'checked', 'route'))])
        # the Weather Service's own zone shapes (worked out separately from its raw outlines, Dec 9, 2026)
        pts = [[32.76, -117.35], [32.62, -117.70], [33.40, -118.00], [33.25, -118.75], [33.6, -119.8], [33.3, -118.9], [34.39, -119.69], [32.783, -117.222]]
        zt = [await pa.evaluate("p => sfcT.plan.zoneAt(p[0], p[1])", q) for q in pts]
        check('forecast zones by their real shapes', zt == ['PZZ740', 'PZZ745', 'PZZ655', 'PZZ655', 'PZZ676', 'PZZ676', 'PZZ650', None], zt)
        # off Long Beach the inner zone runs out past Catalina: an outer-waters advisory doesn't cover a 40 nm plan there, an inner-waters one does
        outer = {'schema': 2, 'at': ms(2026, 12, 9, 19, 30), 'list': [dict(adv['list'][0], zones=['PZZ676'])]}; inner = {'schema': 2, 'at': ms(2026, 12, 9, 19, 30), 'list': [dict(adv['list'][0], zones=['PZZ655'])]}
        po = await page(NOW, landings(D0), store={'sfc.alerts': outer}); O1, to1 = await plan(po, 'Long Beach', 'best', '40', calm=True)
        zo = [await po.evaluate("p => sfcT.plan.zoneAt(p[0], p[1])", [x['lat'], x['lon']]) for x in (O1 or {}).get('spots', [])]
        check('Long Beach, 40 nm: no spot is in the outer waters past Catalina', O1 and zo and 'PZZ655' in zo and 'PZZ676' not in zo and 'not loaded' not in zo, (O1 and [x['n'] for x in O1['spots']], zo))
        check('an outer-waters advisory stays possible when the exact route is unknown', O1 and O1['adv'] and O1['adv']['covers'] is False and 'possible warnings' in to1.lower() and 'May apply · Small Craft Advisory' in to1 and 'Outer waters' in to1 and 'Route could not be checked' in to1 and 'Weather check incomplete' in to1 and O1['verdict']['cls'] == 'good', [l for l in to1.splitlines() if any(k in l.lower() for k in ('advisory', 'warning', 'checked', 'route'))])
        pi = await page(NOW, landings(D0), store={'sfc.alerts': inner}); I1, ti1 = await plan(pi, 'Long Beach', 'best', '40', calm=True)
        check('an inner-waters advisory covers it: first, and the day never reads Good', I1 and I1['adv'] and I1['adv']['covers'] is True and I1['verdict']['cls'] not in ('good', 'early') and ti1.count('Last known · Not rechecked · Small Craft Advisory ·') == 1 and 'Inner waters' in ti1, I1 and (I1.get('adv'), I1.get('verdict')))
        # a long run can end in the next office's water: an advisory there counts, though it isn't one of the harbor's own two zones
        I2, ti2 = await plan(pa, 'Long Beach', 'best', '40', calm=True); z2 = [await pa.evaluate("p => sfcT.plan.zoneAt(p[0], p[1])", [x['lat'], x['lon']]) for x in (I2 or {}).get('spots', [])]
        check('an advisory for the water a spot is in counts, whichever harbor the plan starts from', I2 and (bool(I2.get('adv')) and I2['adv']['covers']) == ('PZZ745' in z2) and ('PZZ745' not in z2 or '10 to 60 nm' in ti2), (z2, I2 and I2.get('adv')))
        check('no page errors (advisory)', not pa.errs and not po.errs and not pi.errs, (pa.errs + po.errs + pi.errs)[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
