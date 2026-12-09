"""The Plan's Best bet goes by what's being caught and today's water (v0.19.0), as agreed with Kyle on Dec 9, 2026:
1. The pick comes from the counts of the landings near the harbor, last three days, for the trip length that matches the range
   (half-day boats inside 15 nm, 3/4-day and full-day boats to 40 nm, overnight and longer beyond). Counts beat the season table.
2. A closed fish is never picked, however many were counted. A fish the app doesn't know can be named alongside but can't be the pick.
3. When the counts can't help (old, none near the harbor), the plan says so and falls back to the season and the water.
4. Backups are always a different place: the same fish if another spot suits it, otherwise halibut or yellowtail. One line each for
   wind, no bite, water off and no bait.
5. An advisory that covers the plan's water is said once, with the waters and the time in plain words, and the day never reads "Good".
    python3 -m http.server 8796 -d web &   then   python3 tools/test_plan_biting.py http://127.0.0.1:8796/"""
import asyncio, json, math, sys, datetime
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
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
            (1, 'dw', '3/4 Day', 80, [['Calico bass', 22, 282, ''], ['Whitefish', 207, 0, ''], ['Sculpin', 140, 0, '']])]
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/'}],
            'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'mb', 'n': 'Mission Bay', 'lat': 32.7643, 'lon': -117.2343}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981}],
            'landings': [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'sf', 'n': 'Seaforth', 'port': 'mb', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'},
                         {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://example.com/', 'src': 'sd'}],
            'trips': [{'d': d(k), 'l': l, 'b': 'Boat', 't': t, 'a': a, 'f': f} for k, l, t, a, f in half + rest], 'have': {'sd': [d(0), d(1), d(2)]}}
def forecast(at_ms, t0):   # a calm day in the Weather Service's units (km/h, m), hour by hour
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': at_ms, 'updated': '2026-12-09T18:00:00+00:00', 'wind': ser(6 * 1.852), 'gust': ser(8 * 1.852), 'dir': ser(270), 'wave': ser(0.6), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(now, land, store=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if land is not None: await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            init = "localStorage.setItem('sfc.test', '1');" + ''.join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in (store or {}).items())
            await pg.add_init_script(init)
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.click("[data-tab=today]"); await pg.wait_for_timeout(300)
            return pg
        async def plan(pg, port, fish, rng, calm=False):
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(600)
            if calm:
                now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
                await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp ? sfcT.plan.stamp() : -1")
            await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await pg.wait_for_function("n => sfcT.plan.stamp && sfcT.plan.stamp() > n", arg=n0, timeout=45000)
            except Exception: return None, ''
            await pg.wait_for_timeout(300)
            return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("document.querySelector('#planOut').innerText")
        NOW = datetime.datetime(2026, 12, 9, 20, 0, tzinfo=UTC); D0 = datetime.date(2026, 12, 8)

        # 1. the counts pick the fish, by trip length; December is outside every one of these fishes' season months in the old table
        pg = await page(NOW, landings(D0))
        P, txt = await plan(pg, 'Mission Bay', 'best', '15')
        check('half day: calico bass, from the half-day boats', P and P['pick'] == 'Calico bass' and P.get('bite') and P['bite']['cls'] == 'half' and P['bite']['anglers'] == 150, P and (P['pick'], P.get('bite')))
        check('half day: the plan shows the counts and credits them', all(s in txt for s in ('150 anglers', '89 calico bass', 'released 265', 'Fish Reports Network')) and 'Lobster' not in txt, txt[:600])
        P2, txt2 = await plan(pg, 'Mission Bay', 'best', '40')
        check('full day: yellowfin, with skipjack named alongside', P2 and P2['pick'] == 'Yellowfin tuna' and P2['bite']['cls'] == 'mid' and (P2.get('with') or '').lower() == 'skipjack' and 'with skipjack' in txt2.lower() and '449 yellowfin' in txt2, P2 and (P2['pick'], P2.get('with'), txt2[:200]))
        P3, txt3 = await plan(pg, 'Mission Bay', 'best', '70')
        check('offshore: from the overnight boats', P3 and P3['pick'] == 'Yellowtail' and P3['bite']['cls'] == 'long' and P3['bite']['anglers'] == 38, P3 and (P3['pick'], P3.get('bite')))
        P4, txt4 = await plan(pg, 'Dana Point Harbor', 'best', '15')
        check('another harbor uses its own landing', P4 and P4['pick'] == 'Calico bass' and P4['bite']['anglers'] == 50 and '13 calico bass' in txt4, P4 and (P4['pick'], P4.get('bite')))
        # Kyle, Dec 9: a released fish counts half. Dana Point's 3/4-day boats kept 22 calico, released 282 and kept 207 whitefish: whitefish is the pick,
        # the line still gives the real numbers, and a deep-rock fish isn't "paired" with anything ("with" is for fish that school together)
        P5, txt5 = await plan(pg, 'Dana Point Harbor', 'best', '40')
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
                check(f"{name}: the {x['k']} backup is the same fish, or halibut or yellowtail", x['fish'] in (Q['pick'], 'Halibut', 'Yellowtail'), x['fish'])
                check(f"{name}: no open-water fish sent into a bay ({x['k']})", not (x['fish'] in ('Yellowtail', 'Yellowfin tuna') and 'Bay' in x['n']), (x['fish'], x['n']))
                for y in bk:   # and never the same place twice, whatever the fish
                    if y is not x and y.get('lat') is not None: check(f"{name}: the {x['k']} and {y['k']} backups are different places", nm((x['lat'], x['lon']), (y['lat'], y['lon'])) >= 1, (x['n'], y['n']))
        check('the backups are on the page', all(s in txt for s in ('If the wind comes up', 'won’t bite', 'If the water is off', 'no bait')), txt[-900:])

        # 2. closed fish are never picked: mid-January, rockfish and sheephead are closed to boats
        J = datetime.datetime(2027, 1, 15, 20, 0, tzinfo=UTC)
        pj = await page(J, landings(datetime.date(2027, 1, 14), half=[(0, 'hm', '1/2 Day AM', 60, [['Rockfish', 500, 0, ''], ['Sheephead', 90, 0, ''], ['Calico bass', 30, 50, ''], ['Giant sea bass', 0, 9, '']])]))
        Pj, txtj = await plan(pj, 'Mission Bay', 'best', '15')
        check('closed fish are never the pick, however many were counted', Pj and Pj['pick'] == 'Calico bass', Pj and Pj['pick'])

        # 3. counts that can't help: a week old, or no landing near the harbor
        ps = await page(NOW, landings(D0, stale=8)); Ps, txts = await plan(ps, 'Mission Bay', 'best', '15')
        check('week-old counts are not used, and the plan says so', Ps and not Ps.get('bite') and 'counts' in txts.lower() and 'calico' not in (Ps['pick'] or '').lower(), Ps and (Ps['pick'], txts[:300]))
        Pn, txtn = await plan(pg, 'Santa Barbara', 'best', '15')
        check('no landing near the harbor: the plan says so', Pn and not Pn.get('bite') and 'no recent counts' in txtn.lower(), txtn[:300])
        check('no page errors', not pg.errs and not pj.errs and not ps.errs, (pg.errs + pj.errs + ps.errs)[:2])

        # 5. an advisory for the waters 10 to 60 nm out, 7 AM Thursday to midnight Thursday night
        ms = lambda *a: int(datetime.datetime(*a, tzinfo=UTC).timestamp() * 1000)
        adv = {'at': ms(2026, 12, 9, 19, 30), 'list': [{'event': 'Small Craft Advisory', 'zones': ['PZZ745'], 'onset': ms(2026, 12, 10, 15), 'ends': ms(2026, 12, 11, 8), 'what': 'Northwest winds with gusts up to 25 kt and steep seas 7 to 11 ft expected.', 'rank': 2}]}
        pa = await page(NOW, landings(D0), store={'sfc.alerts': adv})
        A, txta = await plan(pa, 'Mission Bay', 'best', '40', calm=True)
        check('offshore plan under an advisory: never reads Good, and the forecast is the fresh one', A and A['adv'] and A['adv']['covers'] and A['verdict']['cls'] not in ('good', 'early') and 'saved' not in A['verdict']['txt'] and 'Off the harbor' in A['verdict']['txt'], A and (A.get('adv'), A.get('verdict')))
        check('the advisory is said once, with its waters and its end in plain words', txta.count('Small Craft Advisory') == 1 and '10 to 60 nm' in txta and 'midnight Thursday night' in txta and '12:00 AM' not in txta, txta[:500])
        Bq, txtb = await plan(pa, 'Mission Bay', 'best', '15', calm=True)
        check('inshore plan: the same advisory is noted as outside its water, and the day can still read Good', Bq and Bq['adv'] and not Bq['adv']['covers'] and Bq['verdict']['cls'] == 'good' and txtb.count('Small Craft Advisory') == 1 and 'outside' in txtb, Bq and (Bq.get('adv'), Bq.get('verdict'), txtb[:300]))
        check('no page errors (advisory)', not pa.errs, pa.errs[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
