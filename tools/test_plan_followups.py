"""Trip plan follow-ups (the spec section "Trip plan follow-ups: ranked grounds, break strength, wahoo, a bait line"; the owner's decisions of Dec 12, 2026).
What this file holds the planner to, on the pinned data with the clock fixed:
  1. the known grounds for a fish from a harbor are ranked by the day (water, a strong break near, the forecast there, the run), the owner's order only on a tie,
     and the first one says why it is first; CFG.rankGrounds = false gives his order back;
  2. a temperature break counts by its strength on the app's own map (°F across 2 nm), more within 3 nm of a named bank; a weak one is never a place to run to.
     On the pinned day every offshore break in reach of San Diego is weak, so the yellowfin plans from Mission Bay and Point Loma at 30 and 40 nm lead with a
     named bank, never the weak break 31 nm northwest that v0.32.1 led with. With a strong break drawn in between the Coronado Islands, the 302 and the 371
     (the test adds it to the map), they lead toward it; CFG.planBreaks = false gives the v0.32.1 pick back;
  3. wahoo is a fish the plan knows: a warm-water open-water fish (70°F and up, nothing marked down for warm water), a lead only with 5 or more in the counts and
     the water within 3° of its range;
  4. one bait line, two cases: live squid only when this harbor's own barge lists it (and the line names the report); otherwise, for fish mackerel are a bait for,
     a charted wreck or artificial reef within 1 nm of the run to the first place. Neither: no line. CFG.planBait = false: never a line.
Words: no go, no-go or safe; nothing says where the boats fished. The deploy runs this on the minified build: nothing here depends on app.js's text except the switches' names.
    python3 tools/run_gate.py --only test_plan_followups.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_followups.py)"""
import asyncio, base64, datetime, json, math, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # where the gate starts the clock: 12:15 PM in San Diego on the pinned day
fails, passes, why = [], 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); why.append(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}"); print(why[-1], flush=True)
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians((a[0] + b[0]) / 2)))
def off_run(h, g, p):   # (share of the way along, nm off the straight run from h to g) for the point p
    k = math.cos(math.radians(h[0])); bx, by = (g[1] - h[1]) * k, g[0] - h[0]; px, py = (p[1] - h[1]) * k, p[0] - h[0]; f = (px * bx + py * by) / (bx * bx + by * by)
    return f, math.hypot(px - f * bx, py - f * by) * 60
HARBOR = (33.4578, -117.6925)   # Dana Point Harbor in data/spots.json
DP = {'Dana Point Harbor': ['Yellowtail']}
K5 = [dict(n='Box Canyon', lat=33.2795, lon=-117.5747, r=1.0, conf='confirmed'), dict(n='Aliso pipe', lat=33.4958, lon=-117.7728, r=0.25, conf='sure'),
      dict(n='Salt Creek', lat=33.4757, lon=-117.7352, r=0.75, conf='likely', mpa='Dana Point SMCA'), dict(n='Yellowtail Kelp', lat=33.3126, lon=-117.5071, r=1.0, conf='confirmed'),
      dict(n='San Mateo Point', lat=33.3805, lon=-117.6027, r=1.0, conf='likely')]
for g in K5: g['for'] = DP
BY_RUN = sorted(K5, key=lambda g: nm(HARBOR, (g['lat'], g['lon'])))   # same water, no forecast, no strong break: the run decides
TRI = (32.25, 32.50, -117.62, -117.20)   # the ground between the Coronado Islands, the 302 and the 371 (lat, lat, lon, lon)
in_tri = lambda s: s and TRI[0] <= s['lat'] <= TRI[1] and TRI[2] <= s['lon'] <= TRI[3]
TOWARD = ('Coronado Escarpment', 'Coronado Canyon', 'Coronado Islands (Islas Coronado)', 'The 302', 'The 371')   # the named places on the way to, or in, that ground (not The 182 or 9 Mile Bank, which are off to the west and north)
# a strong break drawn into the pinned map: a north-south line, with the water west of it dT°F warmer over a strip w degrees wide
NEAR302 = dict(lon=-117.56, lat0=32.29, lat1=32.47, dT=2.0, w=0.12)   # passes 1.5 nm east of The 302 and about 0.3 nm from The 371
FARNW = dict(lon=-117.70, lat0=33.08, lat1=33.17, dT=2.0, w=0.12)     # the stretch v0.32.1 led with, 31 nm NW of Mission Bay, made strong; no bank within 3 nm
NEARBOX = dict(lon=-117.585, lat0=33.255, lat1=33.305, dT=2.0, w=0.08)   # through Box Canyon
BANNED = [r"no[- ]?go", r"go for it", r"\bsafe\b", r"\bunsafe\b", r"should go", r"don['’]t go", r"\bgo\b", r"\bAI\b"]
FLEET = [r"\bfleet\b", r"where the (sport)?boats", r"(sport)?boats (are|were|have been) (fishing|working|sitting|at|on|off|near)", r"landings? (is|are|were) fishing", r"commercial"]
def words(text, pats): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in pats if re.search(w, t, re.I)]
def landings(day0, trips):
    d = lambda k: (day0 - datetime.timedelta(days=k)).isoformat()
    return {'v': 1, 'built': day0.isoformat() + 'T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/'}],
            'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4595, 'lon': -117.6981}],
            'landings': [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://example.com/', 'src': 'sd'}, {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://example.com/', 'src': 'sd'}],
            'trips': [{'d': d(k), 'l': l, 'b': f'Boat {i % 2}', 't': t, 'a': a, 'f': f} for i, (k, l, t, a, f) in enumerate(trips)], 'have': {'sd': [d(0), d(1), d(2)]}}
PL_TRIPS = lambda *extra: [(0, 'hm', 'Full Day Offshore', 30, [list(e) + [''] for e in extra] + [['Skipjack', 4, 0, '']]), (1, 'hm', 'Full Day Offshore', 30, [list(e) + [''] for e in extra])]
DP_TRIPS = [(0, 'dw', '1/2 Day AM', 40, [['Calico bass', 13, 100, ''], ['Whitefish', 7, 0, '']]), (1, 'dw', '3/4 Day', 61, [['Whitefish', 62, 0, ''], ['Sculpin', 39, 0, '']])]
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(90)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
def sw(name): return (rf"{name}:\s*(?:true|!0)", f"{name}:false")   # a switch as served, plain or minified
def add_breaks(j, specs):   # the pinned map with strong breaks drawn in: each a line in "brk", and the temperature grid stepped across it
    g = j['grid']; key = 'temp15' if j.get('temp15') else 'temp'; t, b = j[key].split(':', 1); u = bytearray(base64.b64decode(b)); step = 15 if t == 't15' else 10
    for s in specs:
        for iy in range(g['ny']):
            la = g['lat0'] + iy * g['res']
            if not (s['lat0'] - .03 <= la <= s['lat1'] + .03): continue
            for ix in range(g['nx']):
                lo = g['lon0'] + ix * g['res']
                if s['lon'] - s['w'] <= lo < s['lon'] and u[iy * g['nx'] + ix] != 255: u[iy * g['nx'] + ix] = min(254, u[iy * g['nx'] + ix] + round(s['dT'] * 100 / step))
        n = round((s['lat1'] - s['lat0']) / .005); j['brk'].append([[s['lon'], round(s['lat0'] + k * .005, 4)] for k in range(n + 1)])
    j[key] = t + ':' + base64.b64encode(bytes(u)).decode(); return j
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pages = []; seen = []
        async def page(known='ship', land='dp', patches=(), brks=(), bait=None, water=66, chl=0.5, wx=None, now=FIX):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []; pages.append(pg)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            if land is not None:
                body = json.dumps(landings((now - datetime.timedelta(days=1)).date(), DP_TRIPS if land == 'dp' else land))
                await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=body))
            if known != 'ship':
                async def grounds(route):
                    resp = await route.fetch(); j = json.loads(await resp.text()); j['known'] = known
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
                await pg.route("**/data/grounds.json*", grounds)
            if brks:
                async def appj(route):
                    resp = await route.fetch(); await route.fulfill(status=200, content_type='application/json', body=json.dumps(add_breaks(json.loads(await resp.text()), brks)))
                await pg.route("**/data/app.json*", appj)
            if bait is not None:
                async def baitj(route):
                    resp = await route.fetch(); j = json.loads(await resp.text())
                    for bg in j['barges']:
                        if bg['port'] in bait: bg['bait'], bg['asofIso'] = bait[bg['port']]
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
                await pg.route("**/data/bait.json*", baitj)
            if patches:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat in patches:
                        body, n = re.subn(pat[0], pat[1], body, count=1)
                        if n != 1: pg.errs.append(f"switch not found in app.js as served: {pat[0]}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');")
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("o => sfcT.plan.fix(o)", None if water is None else {'t': water, 'chl': chl, 'cur': {'u': .1, 'v': .1}, 'wx': wx or {}})
            return pg
        async def plan(pg, fish='Yellowtail', rng='15', port='Dana Point Harbor'):
            await pg.evaluate("v => { const s = document.querySelector('#port'); if (s.value !== v) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }", pg.ports[port]); await pg.wait_for_timeout(500)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n0, timeout=45000)
            except Exception: return None, ''
            await pg.wait_for_timeout(300); P = await pg.evaluate("sfcT.plan.last()"); txt = await pg.evaluate("document.querySelector('#planOut').innerText"); seen.append(txt.split('📋')[0]); return P, txt
        names = lambda P, k='spots': [s['n'] for s in (P or {}).get(k, [])]
        lead = lambda P: ((P or {}).get('spots') or [None])[0]

        # ---- 1. known grounds ranked by the day
        k5 = await page(known=K5)
        P, t = await plan(k5)
        check("same_water_and_no_forecast_the_known_grounds_rank_by_the_run", P and names(P, 'all')[:5] == [g['n'] for g in BY_RUN], P and names(P, 'all')[:5])
        w0 = (lead(P) or {}).get('why', [])
        check("the_first_ground_says_why_it_is_first_against_the_next", any(w == f"first of 5 known grounds today: a shorter run than {BY_RUN[1]['n']}" for w in w0) and 'first of 5 known grounds today' in t, w0)
        check("and_keeps_its_reserve_flag_in_the_three_reasons_shown", w0[:3] and w0[0] == 'a known yellowtail ground' and 'Dana Point SMCA' in w0[1] and w0[2].startswith('first of 5'), w0)
        calm, rough = {'lo': 4, 'hi': 8, 'seas': 2, 'per': 12}, {'lo': 14, 'hi': 22, 'seas': 6, 'per': 9}
        kw = await page(known=K5, wx={BY_RUN[0]['n']: rough, BY_RUN[1]['n']: rough, '*': calm}); Pw, tw = await plan(kw)
        check("a_rough_forecast_at_the_two_nearest_moves_them_down", Pw and names(Pw, 'all')[:3] == [BY_RUN[2]['n'], BY_RUN[3]['n'], BY_RUN[4]['n']] and set(names(Pw, 'all')[3:5]) == {BY_RUN[0]['n'], BY_RUN[1]['n']}, Pw and names(Pw, 'all')[:5])
        windy = {'lo': 10, 'hi': 16, 'seas': 4, 'per': 9}
        kc = await page(known=K5, wx={'Aliso pipe': calm, '*': windy}); Pc, _ = await plan(kc)
        check("calm_at_aliso_pipe_and_16_kn_elsewhere_aliso_pipe_leads_and_says_a_calmer_forecast", lead(Pc) and lead(Pc)['n'] == 'Aliso pipe' and f"first of 5 known grounds today: a calmer forecast than {BY_RUN[0]['n']}" in lead(Pc)['why'], (names(Pc, 'all')[:5], lead(Pc)))
        kb = await page(known=K5, brks=[NEARBOX], water=None); Pb, _ = await plan(kb)
        bw = (lead(Pb) or {}).get('why', [])
        check("a_strong_break_through_box_canyon_puts_it_first_and_says_so", lead(Pb) and lead(Pb)['n'] == 'Box Canyon' and any('nearer a temperature break' in w for w in bw), (names(Pb, 'all')[:5], bw))
        twin = [dict(K5[1], n='Ground A'), dict(K5[1], n='Ground B')]
        ta = await page(known=twin); Pa, _ = await plan(ta); tb = await page(known=twin[::-1]); Pb2, _ = await plan(tb)
        check("on_a_tie_the_owners_order_decides", Pa and Pb2 and names(Pa, 'all')[:2] == ['Ground A', 'Ground B'] and names(Pb2, 'all')[:2] == ['Ground B', 'Ground A'], (names(Pa, 'all')[:2], names(Pb2, 'all')[:2]))
        check("and_the_lead_says_it_is_level", any('level with' in w for w in (lead(Pa) or {}).get('why', [])), lead(Pa))
        # "level with X on water, run and forecast" only when the runs are level too (the pinned day at 25 nm said it of Aliso pipe, 4.6 nm, against Salt Creek, 2.4 nm)
        lv = await page(land=None, water=None); bad = []
        for rng_ in ('15', '25'):
            Ql, _ = await plan(lv, 'Yellowtail', rng_)
            for w in (lead(Ql) or {}).get('why', []):
                m_ = re.search(r"level with (.+?) on water, run and forecast", w)
                o_ = m_ and next((s for s in Ql['all'] if s['n'] == m_.group(1)), None)
                if m_ and (not o_ or abs(o_['nm'] - lead(Ql)['nm']) >= .5): bad.append((rng_, lead(Ql)['n'], round(lead(Ql)['nm'], 1), m_.group(1), o_ and round(o_['nm'], 1)))
        check("level_on_the_run_is_said_only_when_the_runs_are_level", not bad, bad)
        ko = await page(known=K5, patches=[sw('rankGrounds')]); Po, _ = await plan(ko)
        check("switch_off_the_owners_order_as_in_v0_32_1", Po and names(Po, 'all')[:5] == [g['n'] for g in K5] and not any('first of' in w for s in Po['all'] for w in s['why']), Po and names(Po, 'all')[:5])

        # ---- 2. breaks by strength, more near a named bank. The pinned day's own counts (yellowfin loaded) and water.
        sd = await page(land=None, water=None); res = {}
        for port in ('Mission Bay', 'Point Loma'):
            for rng in ('30', '40'):
                Q, tq = await plan(sd, 'Yellowfin tuna', rng, port); res[(port, rng)] = Q; L0 = lead(Q); tag = f"{port.split()[0].lower()}_{rng}"
                check(f"pinned_day_yellowfin_from_{tag}_nm_leads_with_a_named_bank_not_a_break", L0 and not L0['brk'] and L0['n'] in TOWARD, (names(Q), Q and names(Q, 'all')[:6]))
                check(f"pinned_day_{tag}_no_weak_break_is_offered_at_all", Q and not any(s['brk'] for s in Q['all']), Q and [(s['n'], s.get('str')) for s in Q['all'] if s['brk']])
        print('PINNED-DAY LEADS', json.dumps({f"{k[0]} {k[1]}": names(v) for k, v in res.items()}), flush=True)
        so = await page(land=None, water=None, patches=[sw('planBreaks')]); Qo, _ = await plan(so, 'Yellowfin tuna', '40', 'Mission Bay')
        check("switch_off_the_v0_32_1_pick_the_weak_break_31_nm_northwest", lead(Qo) and lead(Qo)['brk'] and re.match(r"Temperature break 3\d nm NW", lead(Qo)['n']), lead(Qo))
        tri = await page(land=None, water=None, brks=[NEAR302, FARNW]); got = {}
        for port in ('Mission Bay', 'Point Loma'):
            for rng in ('30', '40'):
                Q, tq = await plan(tri, 'Yellowfin tuna', rng, port); L0 = lead(Q); got[(port, rng)] = Q and names(Q); tag = f"{port.split()[0].lower()}_{rng}"
                check(f"strong_breaks_drawn_in_yellowfin_from_{tag}_nm_leads_toward_the_coronados_the_302_and_the_371", in_tri(L0), (names(Q), L0))
                check(f"strong_breaks_drawn_in_{tag}_not_the_equally_strong_break_far_northwest", Q and not any(s['brk'] and s['lat'] > 33 for s in Q['spots'][:1]), names(Q))
        print('STRONG-BREAK LEADS', json.dumps({f"{k[0]} {k[1]}": v for k, v in got.items()}), flush=True)
        try: open('/tmp/plan_followups_leads.json', 'w').write(json.dumps({'pinned': {f"{k[0]} {k[1]}": names(v) for k, v in res.items()}, 'strong': {f"{k[0]} {k[1]}": v for k, v in got.items()}}))
        except OSError: pass   # a note for the person running it; nothing depends on it
        Qt, tt = await plan(tri, 'Yellowfin tuna', '40', 'Mission Bay'); bs = next((s for s in Qt['all'] if s['brk']), None) if Qt else None
        check("the_break_is_named_after_its_bank_and_its_strength_is_stated_in_words", bs and re.match(r"Temperature break near (The 302|The 371)", bs['n']) and any(re.search(r"°F across it in 2 nm: a strong break", w) for w in bs['why']) and any(re.search(r"nm from (The 302|The 371)", w) for w in bs['why']) and bs['str'] >= 1.2, bs)
        nw = await page(land=None, water=None, brks=[FARNW]); Qn, _ = await plan(nw, 'Yellowfin tuna', '40', 'Mission Bay')
        check("with_only_the_far_break_strong_it_leads_a_strong_break_beats_named_ground_without_one", lead(Qn) and lead(Qn)['brk'] and lead(Qn)['lat'] > 33 and lead(Qn)['str'] >= 1.2, (lead(Qn), names(Qn)))
        Qn3, _ = await plan(nw, 'Yellowfin tuna', '30', 'Mission Bay')
        check("and_out_of_range_it_is_not_offered", Qn3 and not any(s['brk'] and s['nm'] > 30 for s in Qn3['all']), Qn3 and names(Qn3, 'all')[:5])

        nb = await page(known=K5); Bn, _ = await plan(nb, 'Bonito', '30'); yb = await page(known=K5, land=DP_TRIPS + [(0, 'dw', '3/4 Day', 25, [['Bonito', 8, 0, '']])]); By, _ = await plan(yb, 'Bonito', '30')
        b0 = next((s for s in (Bn or {}).get('all', []) if s['brk']), None); b1 = next((s for s in (By or {}).get('all', []) if s['brk']), None)
        check("switch_on_the_counts_bonus_for_a_break_counts_by_its_strength_more_than_0_and_at_most_1", b0 and b1 and b0['str'] >= .6 and b0['n'] == b1['n'] and 0 < b1['sc'] - b0['sc'] <= 1.0001 and abs((b1['sc'] - b0['sc']) - min(1, (b0['str'] - .6) / .6)) < .02, (b0, b1))

        # ---- 3. wahoo
        opts = await sd.eval_on_selector_all("#planFish optgroup", "g => g.map(x => [x.label, [...x.querySelectorAll('option')].map(o => o.value)])")
        check("wahoo_is_in_the_plans_offshore_fish", any(lb == 'Offshore' and 'Wahoo' in o for lb, o in opts), opts)
        hw = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1); W1, tw1 = await plan(hw, 'best', '40', 'Point Loma')
        check("with_9_wahoo_in_the_counts_and_74_degree_water_wahoo_lead_past_15_nm", W1 and W1['pick'] == 'Wahoo' and (W1.get('lead') or {}).get('kind') == 'prized' and W1['spots'], W1 and (W1['pick'], W1.get('lead'), names(W1)))
        check("the_wahoo_plan_has_its_how_to_line_and_the_general_limit", 'Troll fast, 12–16 knots, with wire leaders' in tw1 and 'CDFW has no wahoo rule of its own' in tw1 and not W1.get('with'), tw1[-700:])
        wl = [await hw.evaluate("([a, b]) => { const d = sfcT.plan.landDist(a, b); return d ? d.main : null; }", [s['lat'], s['lon']]) for s in (W1 or {}).get('spots', [])]
        check("no_wahoo_place_is_offered_inside_5_nm_of_the_mainland", W1 and W1['spots'] and all(d is not None and d >= 5 for d in wl), W1 and [(s['n'], round(s['nm'], 1), d and round(d, 1)) for s, d in zip(W1['spots'], wl)])
        cw = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=64); W2, _w2 = await plan(cw, 'best', '40', 'Point Loma')
        check("with_the_counts_but_64_degree_water_wahoo_are_not_the_prized_lead_the_counts_alone_name_them", W2 and not W2.get('lead') and 'from today’s water' not in _w2, W2 and (W2['pick'], W2.get('lead')))
        fw = await page(land=PL_TRIPS(('Wahoo', 3, 0), ('Yellowfin tuna', 40, 0)), water=74); W3, _ = await plan(fw, 'best', '40', 'Point Loma')
        check("with_3_wahoo_in_the_counts_yellowfin_lead_not_wahoo", W3 and W3['pick'] == 'Yellowfin tuna', W3 and W3['pick'])
        Wp, _ = await plan(sd, 'best', '60', 'Point Loma')
        check("pinned_day_no_wahoo_in_the_counts_no_wahoo_in_the_best_bet", Wp and Wp['pick'] != 'Wahoo' and 'Wahoo' not in (Wp.get('alts') or []), Wp and (Wp['pick'], Wp.get('alts')))
        hot = await page(water=80); Wh, _ = await plan(hot, 'Wahoo', '60', 'Point Loma'); Wc, _ = await plan(cw, 'Wahoo', '60', 'Point Loma')
        check("at_80_degrees_no_wahoo_place_is_marked_down_as_too_warm", Wh and Wh['all'] and not any('warmer' in w for s in Wh['all'] for w in s['why']) and any('right in' in w for w in Wh['all'][0]['why']), Wh and Wh['all'][:1])
        check("at_64_degrees_the_wahoo_plan_says_cooler", Wc and Wc['all'] and any('cooler than' in w for w in Wc['all'][0]['why']), Wc and Wc['all'][:1])
        jan = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1, now=datetime.datetime(2027, 1, 15, 20, 15, tzinfo=UTC)); jl = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1, now=datetime.datetime(2027, 7, 15, 19, 15, tzinfo=UTC))
        Wj, _ = await plan(jan, 'best', '40', 'Point Loma'); Wl, _ = await plan(jl, 'best', '40', 'Point Loma')
        check("no_month_rule_wahoo_lead_in_january_and_july_alike", Wj and Wl and Wj['pick'] == Wl['pick'] == 'Wahoo', (Wj and Wj['pick'], Wl and Wl['pick']))

        # ---- 4. the bait line
        sq = await page(known=K5, bait={'Dana Point Harbor': (['Squid', '3-5 inch Anchovy'], '2026-12-11T07:30:00-08:00')}); S1, ts1 = await plan(sq)
        check("squid_on_this_harbors_barge_the_line_says_so_and_names_the_report", S1 and (S1.get('baitLine') or {}).get('k') == 'squid' and re.search(r"🦑 Bait stop: the Dana Point bait barge lists squid, as of 7:30 AM \(Everingham Bros\. Bait Co\.\)", ts1), (S1 and S1.get('baitLine'), ts1[:900]))
        So, tso = await plan(sq, 'Calico bass')
        check("squid_is_said_for_any_fish", So and (So.get('baitLine') or {}).get('k') == 'squid', So and So.get('baitLine'))
        oth = await page(known=K5, bait={'Mission Bay': (['Squid'], '2026-12-11T07:30:00-08:00')}); S2, ts2 = await plan(oth)
        check("squid_at_another_harbors_barge_is_not_this_harbors", S2 is not None and not S2.get('baitLine') and 'Bait stop' not in ts2, S2 and S2.get('baitLine'))
        old = await page(known=K5, bait={'Dana Point Harbor': (['Squid'], '2026-12-07T07:30:00-08:00')}); S3, _ = await plan(old)
        check("a_squid_report_4_days_old_says_nothing", S3 is not None and not S3.get('baitLine'), S3 and S3.get('baitLine'))
        und = await page(known=K5, bait={'Dana Point Harbor': (['Squid'], None)}); S4, ts4 = await plan(und)
        check("a_squid_report_with_no_date_says_nothing", S4 is not None and not S4.get('baitLine') and 'Bait stop' not in ts4, S4 and S4.get('baitLine'))
        mk = await page(known=[K5[4]]); M1, tm1 = await plan(mk)
        bl = (M1 or {}).get('baitLine') or {}; L1 = lead(M1)
        f_, o_ = off_run(HARBOR, (L1['lat'], L1['lon']), (bl['lat'], bl['lon'])) if bl.get('lat') and L1 else (None, 99)
        check("mackerel_names_charted_structure_on_the_run_to_the_first_place", bl.get('k') == 'mackerel' and L1['n'] == 'San Mateo Point' and o_ <= 1.0 and 0 <= f_ <= 1 and 'Wheeler North Reef' in bl.get('n', '') and 'mackerel often hold on structure like Wheeler North Reef' in tm1 and 'Not a promise they’re there.' in tm1, (bl, L1, f_, o_))
        mpa = await mk.evaluate("([a, b]) => sfcT.num.mpaAt(a, b)", [bl.get('lat', 0), bl.get('lon', 0)]) if bl.get('lat') else 'none'
        check("and_it_is_outside_every_reserve", mpa is None, mpa)
        # a bait stop is shallow structure: never a wreck hundreds of feet down (the pinned day's San Diego yellowfin plans named a charted wreck in 716 ft)
        dp_ = await page(land=None, water=None); deep = []
        for port_ in ('Point Loma', 'Mission Bay'):
            Qd, _ = await plan(dp_, 'Yellowfin tuna', '30', port_); bd = (Qd or {}).get('baitLine') or {}
            if bd.get('k') == 'mackerel':
                ch = await dp_.evaluate("sfcT.plan.charted()"); m_ = next((c for c in ch if abs(c['lat'] - bd['lat']) < 1e-4 and abs(c['lon'] - bd['lon']) < 1e-4), None)
                ft = int(re.match(r"\d+", m_['dep']).group()) if m_ and m_.get('dep') else None
                if ft is None: dm_ = await dp_.evaluate("([a, b]) => sfcT.num.depthM(a, b)", [bd['lat'], bd['lon']]); ft = dm_ * 3.28084 if dm_ is not None else None
                deep.append((port_, bd.get('n'), ft))
        check("a_mackerel_stop_is_never_structure_deeper_than_200_ft", all(ft is not None and ft <= 200 for _, _, ft in deep), deep)
        M2, _ = await plan(mk, 'Calico bass')
        check("no_mackerel_line_for_a_fish_mackerel_are_not_a_bait_for", M2 is not None and not M2.get('baitLine'), M2 and M2.get('baitLine'))
        Pn, tn = await plan(k5)   # the lead 2.4 nm away, no structure within 1 nm of the run, anchovy at the barge
        check("neither_case_no_line", Pn is not None and not Pn.get('baitLine') and 'Bait stop' not in tn, Pn and Pn.get('baitLine'))
        bo = await page(known=[K5[4]], bait={'Dana Point Harbor': (['Squid'], '2026-12-11T07:30:00-08:00')}, patches=[sw('planBait')]); B0, tb0 = await plan(bo)
        check("switch_off_never_a_line", B0 is not None and not B0.get('baitLine') and 'Bait stop' not in tb0, B0 and B0.get('baitLine'))

        # ---- the words
        allp = '\n'.join(seen)
        check("the_test_read_at_least_30_plans", len(seen) >= 30, len(seen))
        check("no_plan_text_says_go_no_go_safe_or_ai", not words(allp, BANNED), words(allp, BANNED))
        check("no_plan_text_says_or_implies_where_the_boats_fished_or_names_commercial_gear", not words(allp, FLEET), words(allp, FLEET))
        errs = [e for q in pages for e in q.errs]
        check("no_page_errors", not errs, errs[:3])
        await b.close()
    print('\n'.join(why)); print(f"{passes} passed, {len(fails)} failed"); print('ALL PASS' if not fails else 'FAILED: ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
