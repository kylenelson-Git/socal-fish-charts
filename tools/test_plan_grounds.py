"""Trip plan: known grounds, and no month rules (the spec section of that name; the owner's decisions of Dec 12, 2026).
He read a Dana Point yellowtail plan that led with two artificial reefs and a temperature break and said it should point to
Box Canyon or the Aliso pipe. What this file holds the planner to, on the pinned data with the clock fixed:
  1. known grounds are data (data/grounds.json "known", from pipeline/known_grounds.json): general areas, by harbor and by fish;
  2. a known ground leads its fish's plan from its harbor when it is in range and the water is at or above the fish's lower bound,
     and the plan says "a known yellowtail ground";
  3. never beyond the trip's range, never inside a no-take reserve (a limited-take area only when its entry names it, and the plan
     says so), never for a fish under a legal closure; in an advisory zone it is flagged like any spot;
  4. for yellowtail, artificial reefs and a bare temperature break are backups: never first, below real structure;
  5. a temperature break as its own spot keeps its big bonus only with 5 or more of that fish in the counts;
  6. no month decides anything: the same plan with the clock in January, June and October gives the same picks (legal closures aside);
  7. warm water is not marked down for the eight open-water fish, or for white seabass; cold water still is, and other fish keep both ends of their range;
  8. with the known-grounds switch off (CFG.knownGrounds) the plan follows 4 to 7 without them.
The deploy runs this on the minified build: nothing here depends on app.js's exact text except the switch's name.
    python3 tools/run_gate.py --only test_plan_grounds.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_grounds.py)"""
import asyncio, datetime, json, math, os, re, sys
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# Dec 13 evening (Kyle's icons): the app draws its emoji as icons (<i class="ic ic-<name>">). Before reading words, each icon is read back as
# the emoji it stands for, so these checks still see the same symbol in the same place.
ICON_AS_TEXT = """(() => { const M = { rules: '📋', alert: '⚠️', tide: '🌙', go: '➤', stop: '⛔', ok: '✅', catch: '🐟', fishing: '🎣', fish: '🦑', wind: '💨', temps: '🌡️', flag: '🇲🇽', share: '📤' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # where the gate starts the clock: 12:15 PM in San Diego on the pinned day
fails, passes, why = [], 0, []   # why: each failure's line, printed again at the end, where the gate's log shows it
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); why.append(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}"); print(why[-1], flush=True)
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians((a[0] + b[0]) / 2)))
HARBOR = (33.4578, -117.6925)   # Dana Point Harbor in data/spots.json
DP = {'Dana Point Harbor': ['Yellowtail']}
# the five areas as the owner saw them on the map (the tests' own copy, so a later confirmation in the data can't change what is tested)
K5 = [dict(n='Box Canyon', lat=33.2795, lon=-117.5747, r=1.0, conf='confirmed'), dict(n='Aliso pipe', lat=33.4958, lon=-117.7728, r=0.25, conf='sure'),
      dict(n='Salt Creek', lat=33.4757, lon=-117.7352, r=0.75, conf='likely', mpa='Dana Point SMCA'), dict(n='Yellowtail Kelp', lat=33.3126, lon=-117.5071, r=1.0, conf='confirmed'),
      dict(n='San Mateo Point', lat=33.3805, lon=-117.6027, r=1.0, conf='likely')]
for g in K5: g['for'] = DP
ART = re.compile(r'artificial reef|Wheeler North Reef', re.I)
SEASON = [r"in season", r"its season", r"tail end", r"March to July", r"from the season", r"time of year", r"their time", r"\ball year\b(?! at all depths)"]
FLEET = [r"\bfleet\b", r"where the (sport)?boats", r"(sport)?boats (are|were|have been) (fishing|working|sitting|at|on|off|near)", r"landings? (is|are|were) fishing"]
BANNED = [r"no[- ]?go", r"go for it", r"good day", r"\bsafe\b", r"\bunsafe\b", r"not today", r"stay home", r"should go", r"don['’]t go", r"\bgo\b"]
def words(text, pats): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in pats if re.search(w, t, re.I)]
def plan_part(text): return '\n'.join(l for l in text.split('\n') if '📋' not in l)   # all but the rules line, which now sits above the rows: the law's own words under the plan ("Open all year") are CDFW's, not the planner's
def landings(day0, trips):   # day0: the newest report day; trips: (days back, landing, trip type, anglers, [[fish, kept, released, '']])
    d = lambda k: (day0 - datetime.timedelta(days=k)).isoformat()
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/'}],
            'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981}],
            'landings': [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://example.com/', 'src': 'sd'}],
            'trips': [{'d': d(k), 'l': l, 'b': f'Boat {i % 2}', 't': t, 'a': a, 'f': f} for i, (k, l, t, a, f) in enumerate(trips)], 'have': {'sd': [d(0), d(1), d(2)]}}
# Dana Point as on the day he complained: plenty of bottom fish and bass, no yellowtail (and nothing here is ever closed by law)
BASE_TRIPS = [(0, 'dw', '1/2 Day AM', 40, [['Calico bass', 13, 100, ''], ['Whitefish', 7, 0, ''], ['Sculpin', 9, 0, '']]), (1, 'dw', '1/2 Day PM', 30, [['Calico bass', 8, 60, ''], ['Sand bass', 6, 0, '']]),
              (1, 'dw', '3/4 Day', 61, [['Whitefish', 62, 0, ''], ['Calico bass', 6, 125, ''], ['Sculpin', 39, 0, ''], ['Bonito', 1, 0, '']]), (0, 'dw', '3/4 Day', 30, [['Whitefish', 40, 0, ''], ['Sculpin', 20, 0, '']])]
def with_fish(*extra): return BASE_TRIPS + [(0, 'dw', '3/4 Day', 25, [list(e) + [''] for e in extra]), (0, 'dw', '1/2 Day AM', 25, [list(e) + [''] for e in extra])]
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(90)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
OFF = (r"knownGrounds:\s*(?:true|!0)", "knownGrounds:false")   # the switch as served, plain or minified
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pages = []
        async def page(now=FIX, known='ship', land='base', patch=None, store=None, water=66, chl=0.5):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []; pages.append(pg)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))   # no kelp on the map: tools/test_grounds.py covers the kelp beds
            if land is not None:
                body = json.dumps(landings((now - datetime.timedelta(days=1)).date(), BASE_TRIPS if land == 'base' else land))
                await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=body))
            if known != 'ship':   # the app's own grounds file, with this test's list of known grounds in it
                async def grounds(route):
                    resp = await route.fetch(); j = json.loads(await resp.text()); j['known'] = known
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
                await pg.route("**/data/grounds.json*", grounds)
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text(); body, n = re.subn(patch[0], patch[1], body, count=1)
                    if n != 1: pg.errs.append(f"switch not found in app.js as served: {patch[0]}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');" + ''.join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in (store or {}).items()))
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            await fix(pg, water, chl); return pg
        async def fix(pg, t=66, chl=0.5, u=0.1):   # the water pinned (°F, color, a moving current); t=None leaves the pinned day's own water in charge
            await pg.evaluate("o => sfcT.plan.fix(o)", None if t is None else {'t': t, 'chl': chl, 'cur': {'u': u, 'v': u}, 'wx': {}})
        seen = []   # every plan's own words, for the season and go / no-go checks at the end
        async def plan(pg, fish='Yellowtail', rng='15', port='Dana Point Harbor', day=None):
            await pg.evaluate("v => { const s = document.querySelector('#port'); if (s.value !== v) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }", pg.ports[port]); await pg.wait_for_timeout(500)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            if day: await pg.evaluate("d => { const e = document.querySelector(`#planDays [data-day='${d}']`); if (e) e.click(); }", day); await pg.wait_for_timeout(600 if day else 0)
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300); await pg.evaluate(ICON_AS_TEXT); P = await pg.evaluate("sfcT.plan.last()"); txt = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)"); seen.append(plan_part(txt)); return P, txt
        names = lambda P, k='spots': [s['n'] for s in (P or {}).get(k, [])]
        sig = lambda P: P and (P['pick'], names(P), (P.get('lead') or {}).get('kind'), P.get('alts'), [(x['k'], x['n']) for x in P.get('backups', [])])

        # ---- 1. the data as shipped: general areas, by harbor and by fish; nothing unconfirmed, nothing in a no-take reserve
        pg = await page()
        G = await pg.evaluate("fetch('data/grounds.json').then(r => r.json())"); known = G.get('known') or []
        check("the_grounds_file_keeps_its_20_grounds_and_gains_a_known_list", len(G.get('grounds', [])) == 20 and isinstance(known, list) and len(known) >= 5, (len(G.get('grounds', [])), [g.get('n') for g in known]))
        # the notes on how each was placed stay in pipeline/known_grounds.json, not in the file the app sends out: each area there, at the same place, says its source
        KG = {(g['n'], g['lat'], g['lon'], g['r']): g for g in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline', 'known_grounds.json'), encoding='utf-8'))['grounds'] if g.get('ok') is True}
        shape = [g.get('n') for g in known if not (isinstance(g.get('n'), str) and isinstance(g.get('lat'), (int, float)) and isinstance(g.get('lon'), (int, float)) and 0.2 <= g.get('r', 0) <= 1.5
                 and isinstance(g.get('for'), dict) and g['for'] and all(isinstance(v, list) and v for v in g['for'].values()) and g.get('conf') in ('confirmed', 'sure', 'likely') and KG.get((g['n'], g['lat'], g['lon'], g['r']), {}).get('src'))]
        check("no_working_note_goes_out_with_the_app", not [g['n'] for g in known if 'src' in g], [g['n'] for g in known if 'src' in g])
        check("each_known_ground_is_a_general_area_for_named_harbors_and_fish_with_its_source_and_a_confidence_that_lets_it_be_offered", not shape, shape)
        check("the_owners_grounds_for_dana_point_yellowtail_are_in_it", {'Box Canyon', 'Aliso pipe', 'Salt Creek', 'Yellowtail Kelp', 'San Mateo Point'} <= {g['n'] for g in known if 'Yellowtail' in g['for'].get('Dana Point Harbor', [])}, [g.get('n') for g in known])
        # Kyle, Dec 14, 7:39 AM: the San Clemente Basin buoy (about 60 nm out) is offered from Dana Point too, "Yes, when the trip reaches it": the one ground allowed
        # past 15 nm, and only as a "bonus" ground (it must pass the range and the fish's own rules, tools/test_plan_rules.py), never one that leads by right
        SCB = 'San Clemente Basin buoy (46086)'
        far = [(g['n'], round(nm(HARBOR, (g['lat'], g['lon'])), 1)) for g in known if 'Dana Point Harbor' in g['for'] and nm(HARBOR, (g['lat'], g['lon'])) > 15 and g['n'] != SCB]
        check("every_dana_point_ground_is_within_15_nm_of_the_harbor_but_the_san_clemente_basin_buoy", not far, far)
        scb = next((g for g in known if g['n'] == SCB), {})
        check("the_san_clemente_basin_buoy_is_only_a_bonus_ground_from_dana_point", all(scb.get('how', {}).get(f) == 'bonus' for f in scb.get('for', {}).get('Dana Point Harbor', ['?'])), scb.get('how'))
        where = [(g['n'], await pg.evaluate("g => ({ m: sfcT.num.mpaAt(g.lat, g.lon), d: sfcT.num.depthM(g.lat, g.lon) })", g)) for g in known]
        check("no_shipped_ground_is_centred_in_a_no_take_reserve_or_on_land", all(not (w['m'] and w['m']['noTake']) and (w['d'] or 0) > 2 for _, w in where), where)
        check("a_ground_in_a_limited_take_area_names_that_area", all(not w['m'] or next(g for g in known if g['n'] == n).get('mpa') == w['m']['name'] for n, w in where), where)
        check("the_harbor_names_are_the_apps_own", all(h in pg.ports for g in known for h in g['for']), sorted({h for g in known for h in g['for']}))

        # ---- 2. a known ground leads a Dana Point yellowtail plan when the water suits (the shipped data, 66°F)
        P, txt = await plan(pg)
        check("shipped_data_a_known_ground_leads_the_dana_point_yellowtail_plan", P and P['spots'] and P['spots'][0].get('known') and P['spots'][0]['n'] in {g['n'] for g in known}, P and P['spots'][:1])
        check("the_plan_gives_the_reason_in_plain_words", P and P['spots'][0]['why'][0] == 'a known yellowtail ground' and 'a known yellowtail ground' in txt and 'general area' in txt, P and (P['spots'][0].get('why'), txt[:0]))
        check("the_three_places_are_known_grounds_and_none_is_an_artificial_reef", P and len(P['spots']) == 3 and all(s.get('known') and not s.get('art') for s in P['spots']), P and P['spots'])
        other, _ = await plan(pg, port='Oceanside Harbor', rng='20')
        check("a_ground_is_for_its_own_harbor_only", other is not None and not any(s.get('known') for s in other.get('all', [])), other and names(other, 'all')[:6])
        cal, _ = await plan(pg, fish='Calico bass')
        check("and_for_its_own_fish_only", cal is not None and not any(s.get('known') for s in cal.get('all', [])), cal and names(cal, 'all')[:6])

        # ---- 2b. the day he complained (Dec 12, 2026): yellowtail and white seabass were caught at a ground he had named, in December, in water near 71°F, over about 250 ft,
        # while the live plan led with two artificial reefs and a break 16 nm away. On the pinned day's own water (about 71°F off Dana Point), inside the small-boat range:
        await fix(pg, None); bc = next((g for g in known if g['n'] == 'Box Canyon'), {})
        check("box_canyon_is_confirmed_by_the_owner_for_yellowtail_and_white_seabass_from_dana_point", bc.get('conf') == 'confirmed' and {'Yellowtail', 'White seabass'} <= set(bc.get('for', {}).get('Dana Point Harbor', [])), bc)
        for f in ('Yellowtail', 'White seabass'):
            Q, tq = await plan(pg, fish=f, rng='15'); a = (Q or {}).get('all', []); box = next((s for s in a if s['n'] == 'Box Canyon'), None); k = f.lower().replace(' ', '_')
            check(f"december_71_degree_water_the_dana_point_{k}_plan_leads_with_a_known_ground", Q and Q['spots'] and Q['spots'][0].get('known') and not Q['spots'][0].get('art') and Q['spots'][0]['why'][0] == f'a known {f.lower()} ground', Q and Q['spots'][:1])
            check(f"box_canyon_is_offered_for_{k}_inside_the_small_boat_range_in_about_250_ft", box and box.get('known') and box['nm'] <= 15 and 60 < (await pg.evaluate('g => sfcT.num.depthM(g.lat, g.lon)', bc) or 0) < 90, (box, a[:4]))
            check(f"and_the_{k}_plan_marks_no_known_ground_down_for_the_month_or_for_warm_water", box and 69 < next(s['t'] for s in Q['all'] if s['n'] == 'Box Canyon') < 73 and not any(re.search('warmer|season', x) for s in a if s.get('known') for x in s['why']) and '⛔' not in tq, box)
        await fix(pg)
        yb = await page(land=with_fish(('Yellowtail', 12, 0), ('White seabass', 9, 0)), water=71, chl=0.1); Yb, tyb = await plan(yb, 'best', '15')
        check("with_the_boats_catching_them_yellowtail_leads_the_december_best_bet_in_71_degree_water_at_a_known_ground", Yb and Yb['pick'] == 'Yellowtail' and (Yb.get('lead') or {}).get('kind') == 'yellowtail' and Yb['spots'][0].get('known') and '24 total (12 + 12)' in tyb and tyb.count('reported 12 yellowtail') >= 2, Yb and (Yb['pick'], Yb.get('lead'), Yb['spots'][:1]))
        yg = await page(land=with_fish(('Yellowtail', 12, 0), ('White seabass', 9, 0)), water=71, chl=0.5); Wb, twb = await plan(yg, 'best', '15')   # green water: yellowtail steps back, and white seabass are being caught
        check("and_white_seabass_lead_it_when_yellowtail_do_not_december_71_degrees", Wb and Wb['pick'] == 'White seabass' and (Wb.get('lead') or {}).get('kind') == 'wsb' and Wb['spots'][0]['n'] == 'Box Canyon' and '18 total (9 + 9)' in twb and twb.count('reported 9 white seabass') >= 2, Wb and (Wb['pick'], Wb.get('lead'), Wb['spots'][:1]))
        nk = await page(known=[dict(K5[1], conf='needs Kyle'), dict(K5[0], conf='likely')]); Pn2, _ = await plan(nk)
        check("a_ground_marked_needs_kyle_is_simply_not_offered", Pn2 and 'Aliso pipe' not in names(Pn2, 'all') and Pn2['spots'][0]['n'] == 'Box Canyon', Pn2 and names(Pn2, 'all')[:5])

        # ---- the rules, on the five areas as drawn on the owner's map
        for finished in (yb, yg, nk): await finished.context.close()
        k5 = await page(known=K5)
        P5, t5 = await plan(k5, rng='15')
        check("all_five_in_range_rank_ahead_of_everything_else", P5 and [s.get('known') for s in P5['all'][:5]] == [True] * 5 and not any(s.get('known') for s in P5['all'][5:]), P5 and [(s['n'], s.get('known')) for s in P5['all'][:8]])
        # v0.32.2: the grounds are ranked by the day (CFG.rankGrounds, tools/test_plan_followups.py); with that switch off they keep the owner's own order
        k5o = await page(known=K5, patch=(r"rankGrounds:\s*(?:true|!0)", "rankGrounds:false")); P5o, _ = await plan(k5o, rng='15')
        check("known_grounds_come_in_the_owners_own_order", P5o and names(P5o, 'all')[:5] == [g['n'] for g in K5] and names(P5o) == [g['n'] for g in K5[:3]], P5o and names(P5o, 'all')[:5])
        # 3a. never beyond the trip's range
        for rng, out in (('10', {'Box Canyon', 'Yellowtail Kelp'}), ('5', {'Box Canyon', 'Yellowtail Kelp', 'San Mateo Point'})):
            Pr, _ = await plan(k5, rng=rng)
            check(f"a_known_ground_is_never_offered_beyond_a_{rng}_nm_range", Pr and not out & set(names(Pr, 'all')) and all(s['nm'] <= float(rng) + 1e-6 for s in Pr['all']) and Pr['spots'] and Pr['spots'][0].get('known'), Pr and [(s['n'], round(s['nm'], 1)) for s in Pr['all'][:6]])
        # 3b. reserves: dropped in a no-take one; in a limited-take one only when the entry names it, and then the plan says so
        sc = next((s for s in P5['all'] if s['n'] == 'Salt Creek'), None)
        check("a_ground_in_a_limited_take_area_its_entry_names_is_offered_and_flagged", sc and sc.get('known') and any('Dana Point SMCA' in w for w in sc['why'][:3]), sc)
        inres = dict(n='Test ground in the reserve', lat=33.530, lon=-117.790, r=0.5, conf='likely'); inres['for'] = DP
        unnamed = dict(K5[2], n='Salt Creek unnamed'); unnamed.pop('mpa')
        await k5o.context.close()
        r_at = await k5.evaluate("sfcT.num.mpaAt(33.530, -117.790)")
        kr = await page(known=[inres, unnamed, K5[1]]); Pm, _ = await plan(kr)
        check("the_test_ground_really_is_inside_a_no_take_reserve", r_at and r_at['noTake'], r_at)
        check("a_known_ground_inside_a_no_take_reserve_is_dropped", Pm and 'Test ground in the reserve' not in names(Pm, 'all') and 'Aliso pipe' in names(Pm), Pm and names(Pm, 'all')[:6])
        check("a_known_ground_in_a_limited_take_area_its_entry_does_not_name_is_dropped", Pm and 'Salt Creek unnamed' not in names(Pm, 'all'), Pm and names(Pm, 'all')[:6])
        # 3c. a legal closure: sheephead from boats, Jan 1 to the end of February
        sheep = [dict(K5[4], **{'for': {'Dana Point Harbor': ['Sheephead', 'Yellowtail']}})]
        ko = await page(known=sheep); So, tso = await plan(ko, fish='Sheephead')
        check("open_season_the_known_ground_leads_the_sheephead_plan", So and So['spots'] and So['spots'][0]['n'] == 'San Mateo Point' and So['spots'][0]['why'][0] == 'a known sheephead ground', So and So['spots'][:1])
        kc = await page(now=datetime.datetime(2027, 1, 15, 20, 15, tzinfo=UTC), known=sheep); Sc, tsc = await plan(kc, fish='Sheephead'); Yc, _ = await plan(kc)
        check("under_a_legal_closure_the_known_ground_is_not_offered_for_that_fish", Sc is not None and not any(s.get('known') for s in Sc.get('all', [])) and '⛔' in tsc, Sc and (names(Sc, 'all')[:5], tsc[:200]))
        check("and_is_still_offered_that_day_for_a_fish_that_is_open", Yc and Yc['spots'] and Yc['spots'][0]['n'] == 'San Mateo Point', Yc and names(Yc))
        # 3d. an advisory zone: flagged like any other spot
        for finished in (kr, ko, kc): await finished.context.close()
        zone = await k5.evaluate("sfcT.plan.zoneAt(33.4958, -117.7728)"); ms = lambda d: int(d.timestamp() * 1000)
        adv = {'schema': 2, 'at': ms(FIX) - 1800000, 'list': [{'event': 'Small Craft Advisory', 'zones': [zone], 'onset': ms(FIX), 'ends': ms(FIX + datetime.timedelta(days=3)), 'what': 'Northwest winds 20 to 30 kt.', 'rank': 2}]}
        ka = await page(known=[K5[1]], store={'sfc.alerts': adv}); Pa, ta = await plan(ka)
        check("a_known_ground_in_an_advisory_zone_is_flagged_like_any_other_spot", isinstance(zone, str) and Pa and Pa['spots'][0]['n'] == 'Aliso pipe' and Pa['advs'] and Pa['advs'][0]['covers'] and 'Small Craft Advisory' in ta and (Pa['verdict'] or {}).get('cls') != 'good', (zone, Pa and (Pa.get('advs'), Pa.get('verdict'))))

        # ---- 4. yellowtail: artificial reefs and a bare break are backups; the plan he complained about (hand-picked yellowtail, a full day's run, the pinned day's own water)
        async def dec13(pg_):
            await fix(pg_, None); return await plan(pg_, rng='30', day='2026-12-13')
        D_on, td_on = await dec13(k5); await fix(k5)
        await ka.context.close()
        off = await page(known=K5, patch=OFF); D_off, td_off = await dec13(off); await fix(off)
        lead_ok = lambda Q: Q and Q['spots'] and not Q['spots'][0].get('art') and not Q['spots'][0].get('brk') and not ART.search(Q['spots'][0]['n'])
        check("the_dec_13_plan_is_for_sunday_dec_13_from_dana_point", 'Sun Dec 13 from Dana Point Harbor' in td_on and 'Sun Dec 13 from Dana Point Harbor' in td_off, (td_on[:60], td_off[:60]))
        check("the_dec_13_plan_leads_with_a_known_ground_not_an_artificial_reef", lead_ok(D_on) and D_on['spots'][0].get('known'), D_on and D_on['spots'])
        check("switch_off_the_dec_13_plan_still_does_not_lead_with_an_artificial_reef_or_a_bare_break", lead_ok(D_off) and not any(s.get('known') for s in D_off['all']), D_off and D_off['spots'])
        for name, Q in (('on', D_on), ('off', D_off)):
            a = (Q or {}).get('all', []); firstbk = next((i for i, s in enumerate(a) if s.get('bk')), len(a))
            check(f"switch_{name}_every_artificial_reef_and_bare_break_ranks_below_every_other_yellowtail_spot", a and all(s.get('bk') for s in a[firstbk:]) and all(s.get('bk') for s in a if s.get('art') or s.get('brk')) and any(s.get('art') for s in a), [(s['n'], s.get('bk')) for s in a[:10]])
            check(f"switch_{name}_an_artificial_reef_is_not_the_right_kind_of_bottom_for_yellowtail", all('the right kind of bottom' not in ' '.join(s['why']) for s in a if s.get('art')), [(s['n'], s['why']) for s in a if s.get('art')][:3])
        check("switch_off_is_the_same_ranking_with_the_known_grounds_taken_out", D_on and D_off and [s['n'] for s in D_on['all'] if not s.get('known')] == names(D_off, 'all'), (D_on and [s['n'] for s in D_on['all'] if not s.get('known')][:8], D_off and names(D_off, 'all')[:8]))
        only = await page(known=[]); On, ton = await plan(only, rng='5')   # nothing but artificial reefs and open water inside 5 nm
        check("with_only_backups_in_range_the_yellowtail_plan_names_no_first_place_and_says_so", On is not None and not On['spots'] and On.get('all') and all(s.get('bk') for s in On['all']) and 'backup' in ton.lower() and 'Wheeler North Reef' in ton, On and (On['spots'], names(On, 'all'), ton[-600:]))

        # ---- 5. a temperature break as its own spot: the big bonus only with 5 or more of that fish in the counts
        brk = lambda Q: next((s for s in (Q or {}).get('all', []) if s.get('brk')), None)
        # v0.32.2: with CFG.planBreaks on, the bonus counts by the break's strength (tools/test_plan_followups.py); these checks hold the v0.32.1 rule with it off
        BOFF = (r"planBreaks:\s*(?:true|!0)", "planBreaks:false")
        await only.context.close()
        nob = await page(known=K5, patch=BOFF); B0, _ = await plan(nob, fish='Bonito', rng='30'); Y0, _ = await plan(nob, rng='30')
        few = await page(known=K5, land=with_fish(('Bonito', 3, 0), ('Yellowtail', 3, 1)), patch=BOFF); B4, _ = await plan(few, fish='Bonito', rng='30')
        yes = await page(known=K5, land=with_fish(('Bonito', 8, 0), ('Yellowtail', 6, 2)), patch=BOFF); B1, _ = await plan(yes, fish='Bonito', rng='30'); Y1, _ = await plan(yes, rng='30')
        b0, b4, b1, y0, y1 = brk(B0), brk(B4), brk(B1), brk(Y0), brk(Y1)
        check("there_is_a_temperature_break_in_range_to_test_with", all((b0, b4, b1, y0, y1)), [bool(x) for x in (b0, b4, b1, y0, y1)])
        if all((b0, b4, b1, y0, y1)):
            check("a_break_scores_1_point_more_with_5_or_more_of_the_fish_in_the_counts", abs((b1['sc'] - b0['sc']) - 1) < 0.01 and abs((y1['sc'] - y0['sc']) - 1) < 0.01, (b0['sc'], b1['sc'], y0['sc'], y1['sc']))
            check("4_in_the_counts_is_not_5_the_break_keeps_the_small_bonus", abs(b4['sc'] - b0['sc']) < 0.01, (b0['sc'], b4['sc']))
            check("for_yellowtail_a_bare_break_stays_a_backup_even_with_counts_and_never_comes_first", y0.get('bk') and y1.get('bk') and not Y1['spots'][0].get('brk') and not b1.get('bk'), (y0, y1, b1))

        # ---- 6. no month decides anything: the same plans with the clock in January, June and October
        cases = [('Yellowtail', '30', 'Dana Point Harbor'), ('Yellowtail', '15', 'Dana Point Harbor'), ('best', '15', 'Dana Point Harbor'), ('best', '40', 'Dana Point Harbor'), ('Bonito', '40', 'Dana Point Harbor'), ('Dorado', '60', 'Dana Point Harbor'), ('White seabass', '15', 'Point Loma'), ('best', '15', 'Mission Bay')]
        got = {}
        for finished in (nob, few, yes): await finished.context.close()
        for mo in (1, 6, 10):
            pm = await page(now=datetime.datetime(2027, mo, 15, 20, 15, tzinfo=UTC), known=K5, land=with_fish(('Yellowfin tuna', 9, 0)))
            got[mo] = []
            for f, r, port in cases:
                # Repeat the open-water counts test with the same fishing style across months.
                await pm.evaluate("v => document.querySelector('#planOffshore').checked=v", f == 'best' and r == '40')
                got[mo].append(sig((await plan(pm, f, r, port))[0]))
            await pm.context.close()
        for i, c in enumerate(cases):
            check(f"the_same_picks_in_january_june_and_october_{c[0].replace(' ', '_').lower()}_{c[1]}_nm_{c[2].split()[0].lower()}", got[1][i] and got[1][i] == got[6][i] == got[10][i], (got[1][i], got[6][i], got[10][i]))
        check("past_15_nm_a_prized_fish_leads_on_counts_and_water_in_any_month", got[1][3] and got[1][3][0] == 'Yellowfin tuna' and got[1][3][2] == 'prized', got[1][3])
        # what replaced the months: counts. White seabass lead inshore with 5 or more in the boats' counts, in December too; without them halibut does
        ws_land = BASE_TRIPS + [(0, 'hm', '1/2 Day AM', 50, [['White seabass', 12, 0, ''], ['Calico bass', 29, 55, '']])]
        pw = await page(land=ws_land, water=71); W1, tw1 = await plan(pw, 'best', '15', 'Point Loma')
        check("white_seabass_lead_inshore_in_december_when_the_boats_are_catching_them", W1 and W1['pick'] == 'White seabass' and (W1.get('lead') or {}).get('kind') == 'wsb' and 'Half-day trips reported 12 white seabass' in tw1, W1 and (W1['pick'], W1.get('lead')))
        pn = await page(land=BASE_TRIPS + [(0, 'hm', '1/2 Day AM', 50, [['Calico bass', 29, 55, '']])]); W0, tw0 = await plan(pn, 'best', '15', 'Point Loma')
        check("with_no_white_seabass_in_the_counts_halibut_leads_and_the_plan_says_so_without_a_month", W0 and W0['pick'] == 'Halibut' and 'white seabass' in tw0.lower() and 'March' not in tw0, W0 and (W0['pick'], W0.get('lead')))
        # past 15 nm with no prized fish in the counts: what the boats are catching leads, at any water temperature (it used to be bluefin "in season")
        N40, tn40 = await plan(pg, 'best', '40')
        check("past_15_nm_without_5_of_a_prized_fish_in_the_counts_what_the_boats_are_catching_leads", N40 and N40['pick'] == 'Whitefish' and not N40.get('lead'), N40 and (N40['pick'], N40.get('lead')))

        # ---- 7. warm water is not marked down for the open-water fish; cold water still is; other fish keep both ends
        WARM = ['Yellowtail', 'Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Skipjack', 'Dorado', 'Bonito', 'Barracuda', 'White seabass']
        for finished in (pw, pn): await finished.context.close()
        hot = await page(known=K5, water=78); bad = {}; none = []
        for f in WARM:
            Q, _ = await plan(hot, fish=f, rng='60'); a = (Q or {}).get('all', [])
            if not a: none.append(f)
            w = [(s['n'], x) for s in a for x in s['why'] if 'warmer' in x]
            if w: bad[f] = w[:2]
        check("at_78_degrees_no_place_is_marked_down_as_too_warm_for_the_eight_open_water_fish_or_white_seabass", not bad and not none, (bad, none))
        Yh, _ = await plan(hot, rng='15'); score = lambda Q, n: next((s['sc'] for s in (Q or {}).get('all', []) if s['n'] == n), None)
        check("yellowtail_at_78_degrees_scores_as_it_does_at_66", score(Yh, 'Aliso pipe') is not None and abs(score(Yh, 'Aliso pipe') - score(P5, 'Aliso pipe')) < 0.01 and Yh['spots'][0].get('known'), (score(Yh, 'Aliso pipe'), score(P5, 'Aliso pipe')))
        Ch, _ = await plan(hot, fish='Calico bass', rng='15'); Sh, _ = await plan(hot, fish='Opah', rng='60')
        check("calico_bass_and_opah_keep_their_upper_bound", Ch and any('warmer than' in x for s in Ch['all'] for x in s['why']) and Sh is not None and all('right in' not in x for s in Sh.get('all', []) for x in s['why']), (Ch and Ch['all'][:1], Sh and Sh.get('all', [])[:1]))
        await hot.context.close()
        cold = await page(known=K5, water=59); Yk, _ = await plan(cold, rng='15'); a = (Yk or {}).get('all', [])
        check("below_its_lower_bound_a_known_ground_does_not_rank_first_by_right_and_the_plan_says_cooler", a and all(any('cooler than' in x for x in s['why']) for s in a if s.get('known')) and score(Yk, 'Aliso pipe') < score(P5, 'Aliso pipe') - 1.5, a[:3])
        k5c = [dict(K5[1])] ; kcold = await page(known=k5c, water=59); Yq, _ = await plan(kcold, rng='20'); aq = (Yq or {}).get('all', [])
        check("in_cold_water_real_structure_can_outrank_a_known_ground", aq and any(s.get('known') for s in aq) and all(s['sc'] >= aq[i + 1]['sc'] - 1e-9 for i, s in enumerate(aq[:-1]) if not s.get('bk') and not aq[i + 1].get('bk')), [(s['n'], round(s['sc'], 2)) for s in aq[:5]])

        # ---- 8. the switch off, away from Dana Point: nothing else moves
        for finished in (cold, kcold): await finished.context.close()
        M_on, _ = await plan(k5, 'best', '15', 'Mission Bay'); M_off, _ = await plan(off, 'best', '15', 'Mission Bay'); O_on, _ = await plan(k5, 'Yellowtail', '40', 'Oceanside Harbor'); O_off, _ = await plan(off, 'Yellowtail', '40', 'Oceanside Harbor')
        check("the_switch_changes_nothing_for_a_harbor_with_no_known_grounds", sig(M_on) and sig(M_on) == sig(M_off) and sig(O_on) and sig(O_on) == sig(O_off), (sig(M_on), sig(M_off), sig(O_on), sig(O_off)))
        Yo, _ = await plan(off, rng='15')
        check("switch_off_a_dana_point_yellowtail_plan_has_no_known_ground_and_leads_with_real_structure_when_there_is_some", Yo is not None and not any(s.get('known') for s in Yo.get('all', [])) and (not Yo['spots'] or not Yo['spots'][0].get('bk')), Yo and Yo['spots'])

        # ---- a second real case (Dec 12, 2026): the San Diego day boats were loaded with yellowfin in 71°F water. Nothing in this build may keep yellowfin out of a December plan,
        # and no place offered for them is an artificial reef. (Which break leads is not this build's business; see the report.) The pinned day's own counts and water.
        for finished in (pg, k5, off): await finished.context.close()
        sd = await page(land=None, water=None)
        await sd.check('#planOffshore')
        for port, rng in (('Mission Bay', '30'), ('Mission Bay', '40'), ('Point Loma', '30'), ('Point Loma', '40')):
            Q, tq = await plan(sd, 'best', rng, port)
            check(f"december_yellowfin_lead_the_best_bet_from_{port.split()[0].lower()}_{port.split()[1].lower()}_at_{rng}_nm_on_the_pinned_days_counts_and_water", Q and Q['pick'] == 'Yellowfin tuna' and (Q.get('lead') or {}).get('kind') == 'prized' and Q['spots'] and not any(s.get('art') or s.get('known') for s in Q['spots']) and not any('warmer' in x for s in Q['all'] for x in s['why']), Q and (Q['pick'], Q.get('lead'), names(Q)))

        # ---- the words: no plan states a season, and none says go, no-go or safe
        allp = '\n'.join(seen)
        check("the_test_read_at_least_60_plans", len(seen) >= 60, len(seen))
        check("no_plan_text_states_a_season", not words(allp, SEASON), [(w, re.search('.{60}' + w + '.{40}', allp, re.I | re.S).group(0) if re.search('.{60}' + w + '.{40}', allp, re.I | re.S) else '') for w in words(allp, SEASON)])
        check("no_plan_text_says_go_no_go_or_safe", not words(allp, BANNED), words(allp, BANNED))
        check("no_plan_text_says_or_implies_where_the_boats_fished", not words(allp, FLEET) and 'fishing locations and catch odds are unknown' in allp.lower(), words(allp, FLEET))   # Kyle, Dec 12: counts are what is biting out of a port, never where
        errs = [e for q in pages for e in q.errs]
        check("no_page_errors", not errs, errs[:3])
        await b.close()
    print('\n'.join(why)); print(f"{passes} passed, {len(fails)} failed"); print('ALL PASS' if not fails else 'FAILED: ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
