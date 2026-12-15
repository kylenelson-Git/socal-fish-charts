"""Best bet by catch per angler (Kyle's live review, Dec 15, 2026; plans/design-b-dec15.md, part 1).
The Dec 15 plan said "Best bet: Halibut" from Mission Bay while its own counts showed 173 anglers kept 1 halibut against 99 calico and 33 bonito.
Now the plan ranks the fish by what the boats near the harbor caught per angler (the harbor's own landing weighted most, nearer days most),
times how well today's water suits each fish, and says how sure it is in one word ("strong", "fair", "thin data") with one short line why.
  1. the Dec 15 counts at Mission Bay: calico leads, "strong", "99 calico kept for 173 anglers this week at Mission Bay ... landings";
     the Home card (Your plan) and the shared text say it too;
  2. thin counts: halibut still leads inside 15 nm, and the plan says "thin data" rather than guessing loudly;
  3. middling counts: "fair";
  4. a fish the user picks stays picked, with no confidence word;
  5. a busy landing 19 nm off counts for less than the harbor's own (Oceanside's calico over Dana Point's sand bass);
  6. counts paused (the landings data carries the last counts and paused: true; the fish-count switch, branch fishcount-switch): no ranking from
     counts and no old counts shown as current; the plan falls back to the water, says "no recent counts", and nothing errors.
Owner's rules kept (decisions log): counts work at landing level only (Dec 12: the line names landings, never a ground or a place); the water fit
is each fish's fixed range, never learned from counts (Dec 13); pelagic counts feed a pelagic pick only (Dec 14).
    python3 tools/run_gate.py --only test_plan_bestbet.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_bestbet.py)"""
import asyncio, json, math, sys, datetime
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
fails, passes = [], 0
def check(name, ok, got=''):
    global passes
    if ok: passes += 1; print(f'PASS {name}')
    else: fails.append(name); print(f'FAIL {name}: {str(got)[:500]}')
UTC = datetime.timezone.utc
PORTS = [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'mb', 'n': 'Mission Bay', 'lat': 32.7643, 'lon': -117.2343},
         {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981}, {'id': 'os', 'n': 'Oceanside', 'lat': 33.2103, 'lon': -117.3951}]
LANDS = [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'sf', 'n': 'Seaforth', 'port': 'mb', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'},
         {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'oh', 'n': 'Oceanside landing', 'port': 'os', 'city': 'Oceanside', 'url': 'https://example.com/', 'src': 'sd'}]
def landings(day0, trips, paused=False):   # trips: (days before day0, landing, trip, anglers, [[fish, kept, released, '']]); boats are named apart so no count reads as one boat's
    d = lambda k: (day0 - datetime.timedelta(days=k)).isoformat()
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/'}],
            'ports': PORTS, 'landings': LANDS, 'trips': [{'d': d(k), 'l': l, 'b': f'Boat {i}', 't': t, 'a': a, 'f': f} for i, (k, l, t, a, f) in enumerate(trips)], 'have': {'sd': [d(0), d(1), d(2)]}, **({'paused': True} if paused else {})}
# Dec 15's evidence: 173 anglers on the half-day boats, 99 calico, 33 bonito, 1 halibut
DEC15 = [(0, 'sf', '1/2 Day AM', 60, [['Calico bass', 40, 0, ''], ['Bonito', 12, 0, ''], ['Halibut', 1, 0, '']]),
         (1, 'sf', '1/2 Day PM', 63, [['Calico bass', 35, 0, ''], ['Bonito', 11, 0, '']]),
         (2, 'hm', '1/2 Day AM', 50, [['Calico bass', 24, 0, ''], ['Bonito', 10, 0, '']])]
THIN = [(0, 'sf', '1/2 Day AM', 12, [['Calico bass', 3, 2, '']])]
FAIR = [(0, 'sf', '1/2 Day AM', 30, [['Calico bass', 15, 0, '']]), (1, 'sf', '1/2 Day PM', 30, [['Calico bass', 12, 0, '']])]
# Oceanside's own boats: calico; Dana Point's, 19 nm up the coast: more sand bass. Weighted by distance, the harbor's own count leads
FAR = [(0, 'oh', '1/2 Day AM', 40, [['Calico bass', 30, 0, '']]), (1, 'oh', '1/2 Day AM', 35, [['Calico bass', 20, 0, '']]),
       (0, 'dw', '1/2 Day AM', 60, [['Sand bass', 60, 0, '']]), (1, 'dw', '1/2 Day PM', 60, [['Sand bass', 55, 0, '']])]
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': at_ms, 'updated': '2026-12-15T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
NOW = datetime.datetime(2026, 12, 15, 20, 0, tzinfo=UTC); D0 = datetime.date(2026, 12, 14)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(trips, paused=False):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)))
            await pg.clock.set_fixed_time(NOW)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            land = landings(D0, trips, paused); await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');")
            await pg.goto(BASE + "index.html#plan"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("sfcT.plan.fix({ t: 66, chl: 0.5, cur: { u: 0.1, v: 0.1 }, wx: {} })")
            return pg
        async def plan(pg, port, fish='best', rng='15'):
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(600)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp()")
            await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n0, timeout=45000)
            except Exception: return None, '', ''
            await pg.wait_for_timeout(600)
            return (await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("document.querySelector('#planOut').innerText"),
                    await pg.evaluate("document.querySelector('#hpgYour').innerText.replace(/\\s+/g, ' ')"))
        conf = lambda P: (P or {}).get('conf') or {}

        pg = await page(DEC15)
        P, txt, card = await plan(pg, 'Mission Bay')
        check('dec15_counts_calico_leads_not_halibut', P and P['pick'] == 'Calico bass', P and (P['pick'], P.get('lead')))
        check('dec15_confidence_is_strong', conf(P).get('word') == 'strong', conf(P))
        why = conf(P).get('why', '')
        check('dec15_why_line_gives_the_raw_numbers', '99 calico' in why and '173 anglers' in why and 'this week' in why and 'Mission Bay' in why and 'landings' in why, why)
        check('dec15_plan_shows_the_word_and_the_line', 'Confidence: strong' in txt and '99 calico' in txt, txt[:600])
        check('dec15_home_card_shows_it', 'strong' in card.lower() and '99 calico' in card, card)
        rk = conf(P).get('rank') or []
        check('dec15_bonito_and_halibut_ranked_below', rk[:1] == ['Calico bass'] and 'Bonito' in rk and 'Halibut' in rk and rk.index('Bonito') < rk.index('Halibut'), rk)
        share = await pg.evaluate("sfcT.plan.shareText ? sfcT.plan.shareText() : ''")
        check('dec15_shared_text_says_it', 'Confidence: strong' in share and '99 calico' in share, share[:400])
        Pm, txtm, _ = await plan(pg, 'Mission Bay', 'Halibut')
        check('a_picked_fish_stays_picked', Pm and Pm['pick'] == 'Halibut' and not conf(Pm) and 'Confidence:' not in txtm, Pm and (Pm['pick'], conf(Pm)))
        check('no_page_errors_dec15', not pg.errs, pg.errs[:2])

        pt = await page(THIN)
        Pt, txtt, cardt = await plan(pt, 'Mission Bay')
        check('thin_counts_halibut_still_leads_inside_15_nm', Pt and Pt['pick'] == 'Halibut', Pt and (Pt['pick'], Pt.get('lead')))
        check('thin_counts_say_thin_data', conf(Pt).get('word') == 'thin data' and 'Confidence: thin data' in txtt and 'thin data' in cardt.lower(), (conf(Pt), txtt[:500], cardt))
        check('thin_counts_why_says_how_few', '12 anglers' in conf(Pt).get('why', ''), conf(Pt))

        pf = await page(FAIR)
        Pf, txtf, _ = await plan(pf, 'Mission Bay')
        check('middling_counts_are_fair', Pf and Pf['pick'] == 'Calico bass' and conf(Pf).get('word') == 'fair' and '27 calico' in conf(Pf).get('why', '') and '60 anglers' in conf(Pf).get('why', ''), Pf and (Pf['pick'], conf(Pf)))

        po = await page(FAR)
        Po, txto, _ = await plan(po, 'Oceanside Harbor')
        check('the_harbors_own_landing_outweighs_one_19_nm_off', Po and Po['pick'] == 'Calico bass' and 'Oceanside' in conf(Po).get('why', '') and '50 calico' in conf(Po).get('why', ''), Po and (Po['pick'], conf(Po)))
        check('the_line_names_landings_only_never_a_place', all(w not in conf(x).get('why', '') for x in (P, Pf, Po) for w in (' nm', 'Bank', 'Kelp', 'Point Loma kelp', 'off ')), [conf(x).get('why') for x in (P, Pf, Po)])
        pp = await page(DEC15, paused=True)
        Pp, txtp, cardp = await plan(pp, 'Mission Bay')
        check('paused_counts_no_ranking_from_counts', Pp and conf(Pp).get('word') == 'no recent counts' and not conf(Pp).get('rank') and not Pp.get('bite'), Pp and (Pp['pick'], conf(Pp), Pp.get('bite')))
        check('paused_counts_not_shown_as_current', '173 anglers' not in txtp and '99 calico' not in txtp and 'What’s biting' not in txtp and 'Confidence: no recent counts' in txtp and 'no recent counts' in cardp.lower(), (txtp[:600], cardp))
        Pp2, txtp2, _ = await plan(pp, 'Mission Bay', 'best', '40')
        check('paused_counts_past_15_nm_too', Pp2 and conf(Pp2).get('word') == 'no recent counts' and not Pp2.get('bite') and '173 anglers' not in txtp2, Pp2 and (Pp2['pick'], conf(Pp2)))
        check('no_page_errors_paused', not pp.errs, pp.errs[:2])
        check('no_page_errors', not (pt.errs or pf.errs or po.errs), (pt.errs + pf.errs + po.errs)[:2])
        await b.close()
    print(f'{passes} passed, {len(fails)} failed')
    if fails: print('FAILED:', fails); sys.exit(1)
    print('ALL PASS')
asyncio.run(main())
