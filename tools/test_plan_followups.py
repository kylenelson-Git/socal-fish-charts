"""Trip plan follow-ups (the spec section "Trip plan follow-ups: ranked grounds, break strength, wahoo, a bait line"; the owner's decisions of Dec 12, 2026).
What this file holds the planner to, on the pinned data with the clock fixed:
  1. the known grounds for a fish from a harbor start in the owner's order (pipeline/known_grounds.json); the day moves one only for a clear reason, and says so:
     down when its water is under the fish's low end, or its forecast is 8 kn windier or 2 ft rougher than the calmest of the others (the owner's numbers, Dec 13; they were 5 kn and 1 ft); up when a moderate or
     strong break is within 2 nm of it (a weak one is said as a fact and moves nothing). The run never reorders them, so the range setting never flips the lead. CFG.rankGrounds = false: his order, as in v0.32.1.
     A ground inside a protected area carries the area's rule line wherever the plan names it as a place;
  2. every temperature break the map draws counts (the pipeline draws from 0.22°F a nm); its strength is read off the app's map (°F a nm at its sharpest,
     smoothed as the pipeline smooths) and said in a number and a word (weak, moderate, sharp: from 0.33 and 0.5°F a nm, Kyle, Dec 13). The break shown is the strongest near a named bank, else the
     strongest; it never ranks above a known ground or named structure in range, and leads only when nothing else is in range. The yellowfin plans from
     Mission Bay and Point Loma at 30 and 40 nm lead toward the Coronado Islands, the 302 and the 371 on structure, with the day's breaks still listed below it;
     CFG.planBreaks = false gives the v0.32.1 pick back;
  3. wahoo is a fish the plan knows: a warm-water open-water fish (70°F and up, nothing marked down for warm water), a lead only with 5 or more in the counts and
     the water within 3° of its range;
  4. one bait line, two cases: live squid only when this harbor's own barge lists it (and the line names the report); otherwise, for fish mackerel are a bait for,
     a charted wreck or artificial reef within 1 nm of the run to the first place. Neither: no line. CFG.planBait = false: never a line.
Words: no go, no-go or safe; nothing says where the boats fished. The deploy runs this on the minified build: nothing here depends on app.js's text except the switches' names.
    python3 tools/run_gate.py --only test_plan_followups.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_followups.py)"""
import asyncio, base64, datetime, json, math, re, sys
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
TRI = (32.25, 32.50, -117.62, -117.20)   # the ground between the Coronado Islands, the 302 and the 371 (lat, lat, lon, lon)
in_tri = lambda s: s and TRI[0] <= s['lat'] <= TRI[1] and TRI[2] <= s['lon'] <= TRI[3]
TOWARD = ('Coronado Escarpment', 'Coronado Canyon', 'Coronado Islands (Islas Coronado)', 'The 302', 'The 371')   # the named places on the way to, or in, that ground (not The 182 or 9 Mile Bank, which are off to the west and north)
# a strong break drawn into the pinned map: a north-south line, with the water west of it dT°F warmer over a strip w degrees wide
NEAR302 = dict(lon=-117.56, lat0=32.29, lat1=32.47, dT=2.0, w=0.12)   # passes 1.5 nm east of The 302 and about 0.3 nm from The 371
FARNW = dict(lon=-117.70, lat0=33.08, lat1=33.17, dT=2.0, w=0.12)     # the stretch v0.32.1 led with, 31 nm NW of Mission Bay, made strong; no bank within 3 nm
EASTSMP = dict(lon=-117.583, lat0=33.365, lat1=33.395, dT=2.0, w=0.08)   # 1 nm east of San Mateo Point
FLATSMP = (33.30, 33.46, -117.70, -117.50)   # level water around San Mateo Point, so a drawn step's strength is the step alone
WEAKSMP = dict(EASTSMP, dT=0.3, flat=FLATSMP)   # about 0.19°F a nm on the app's map: weak
MODSMP = dict(EASTSMP, dT=0.6, flat=FLATSMP)    # about 0.37°F a nm: moderate
FARSMP = dict(lon=-117.555, lat0=33.365, lat1=33.395, dT=2.0, w=0.08)    # 2.4 nm east of it: too far to move it
OFFMB = dict(lon=-117.432, lat0=32.735, lat1=32.765, dT=2.0, w=0.08)     # 9.7 nm west of Mission Bay, 8.5 nm off the mainland, in 1,400 ft, with no named place inside 10 nm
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
        if s.get('flat'):   # level the water in a box first (its mean), so the break's strength is the step drawn and nothing else
            la0, la1, lo0, lo1 = s['flat']; cells = [iy * g['nx'] + ix for iy in range(g['ny']) if la0 <= g['lat0'] + iy * g['res'] <= la1 for ix in range(g['nx']) if lo0 <= g['lon0'] + ix * g['res'] <= lo1 and u[iy * g['nx'] + ix] != 255]
            m = round(sum(u[c] for c in cells) / len(cells))
            for c in cells: u[c] = m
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
        async def page(known='ship', land='dp', patches=(), brks=(), bait=None, water=66, chl=0.5, wx=None, now=FIX, clear_brk=False, tAt=None):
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
            if brks or clear_brk:
                async def appj(route):
                    resp = await route.fetch(); j = json.loads(await resp.text())
                    if clear_brk: j['brk'] = []   # no breaks on the map but the ones the test draws
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(add_breaks(j, brks)))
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
            await pg.evaluate("o => sfcT.plan.fix(o)", None if water is None else {'t': water, 'chl': chl, 'cur': {'u': .1, 'v': .1}, 'wx': wx or {}, **({'tAt': tAt} if tAt else {})})
            return pg
        async def plan(pg, fish='Yellowtail', rng='15', port='Dana Point Harbor', offshore=False):
            await pg.evaluate("v=>document.querySelector('#planOffshore').checked=v", offshore)
            await pg.evaluate("v => { const s = document.querySelector('#port'); if (s.value !== v || !sfcT.home.portSet()) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }", pg.ports[port]); await pg.wait_for_timeout(500)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300); await pg.evaluate(ICON_AS_TEXT); P = await pg.evaluate("sfcT.plan.last()"); txt = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)"); seen.append('\n'.join(l for l in txt.split('\n') if '📋' not in l)); return P, txt
        async def done(*pgs):   # close a page the test has finished with (its errors stay counted): keeps memory and time down on a 2-core machine
            for q in pgs: await q.context.close()
        names = lambda P, k='spots': [s['n'] for s in (P or {}).get(k, [])]
        lead = lambda P: ((P or {}).get('spots') or [None])[0]

        # ---- 1. known grounds: the owner's order (pipeline/known_grounds.json) is the starting order; the day moves a ground only for a clear reason
        GN = [g['n'] for g in K5]
        kn = lambda P: [s['n'] for s in (P or {}).get('all', []) if s['known']]
        why_of = lambda P, n: next((s['why'] for s in (P or {}).get('all', []) if s['n'] == n), [])
        moved = lambda P: [(s['n'], w) for s in (P or {}).get('all', []) for w in s['why'] if w.startswith('moved ')]
        calm, windy9, windy7 = {'lo': 4, 'hi': 8, 'seas': 2, 'per': 12}, {'lo': 13, 'hi': 17, 'seas': 2, 'per': 12}, {'lo': 11, 'hi': 15, 'seas': 3.5, 'per': 12}   # windy7: 7 kn windier and seas 1.5 ft higher, both under the gap
        k5 = await page(known=K5, clear_brk=True)
        P, t = await plan(k5)
        check("every_ground_equal_gives_the_owners_order_exactly", P and names(P, 'all')[:5] == GN and names(P) == GN[:3], P and names(P, 'all')[:5])
        check("and_nothing_says_moved_when_nothing_moved", P and not moved(P) and 'first of' not in t, P and moved(P))
        kr = await page(known=K5, clear_brk=True, wx={'Aliso pipe': windy9, '*': calm}); orders = {}
        for rng in ('10', '15', '25', '40'):
            Q, _ = await plan(kr, rng=rng); orders[rng] = kn(Q)
        full = orders['40']; await done(kr)
        check("the_range_setting_never_reorders_the_grounds_that_stay_in_range", len(full) == 5 and all(o and o == [n for n in full if n in o] for o in orders.values()), orders)
        check("and_the_lead_does_not_flip_between_15_25_and_40_nm", orders['15'][:1] == orders['25'][:1] == orders['40'][:1] == ['Box Canyon'], orders)
        kc = await page(known=K5, clear_brk=True, tAt=[[33.2795, -117.5747, 1.5, 60.0]]); Pc, _ = await plan(kc); await done(kc)
        check("box_canyon_in_60_degree_water_drops_below_every_ground_in_its_fishs_range", kn(Pc)[:4] == GN[1:] and kn(Pc)[4:5] == ['Box Canyon'], kn(Pc))
        check("and_says_why_in_plain_words", 'moved down: 60°F, below the 63°F low end of its range' in why_of(Pc, 'Box Canyon'), why_of(Pc, 'Box Canyon'))
        kw = await page(known=K5, clear_brk=True, wx={'Box Canyon': windy9, '*': calm}); Pw, tw = await plan(kw); await done(kw)
        check("box_canyon_9_kn_windier_than_the_rest_moves_down", kn(Pw) == GN[1:] + ['Box Canyon'], kn(Pw))
        check("and_says_by_how_much_against_which_ground", 'moved down: forecast 9 kn windier than Aliso pipe' in why_of(Pw, 'Box Canyon'), why_of(Pw, 'Box Canyon'))
        k4 = await page(known=K5, clear_brk=True, wx={'Box Canyon': windy7, '*': calm}); P4, _ = await plan(k4); await done(k4)
        check("7_kn_windier_and_seas_1_5_ft_higher_are_under_the_8_kn_2_ft_gap_the_order_stays", kn(P4) == GN and not moved(P4), (kn(P4), moved(P4)))
        ks = await page(known=K5, clear_brk=True, wx={'Box Canyon': dict(calm, seas=4.5), '*': calm}); Ps, _ = await plan(ks); await done(ks)
        check("seas_2_5_ft_higher_moves_it_down_and_says_so", kn(Ps) == GN[1:] + ['Box Canyon'] and 'moved down: seas 2.5 ft higher than Aliso pipe' in why_of(Ps, 'Box Canyon'), (kn(Ps), why_of(Ps, 'Box Canyon')))
        kb = await page(known=K5, clear_brk=True, brks=[EASTSMP]); Pb, _ = await plan(kb); await done(kb)
        bw = why_of(Pb, 'San Mateo Point')
        check("a_break_1_nm_from_san_mateo_point_moves_it_up_to_first", kn(Pb) == ['San Mateo Point'] + [n for n in GN if n != 'San Mateo Point'], kn(Pb))
        check("and_says_where_the_break_is_and_how_strong", any(re.fullmatch(r"moved up: a sharp break 1\.\d nm E(NE|SE)?", w) for w in bw) and bw[:2] and bw[1].startswith('moved up'), bw)
        kf = await page(known=K5, clear_brk=True, brks=[FARSMP]); Pf, _ = await plan(kf); await done(kf)
        kwk = await page(known=K5, clear_brk=True, brks=[WEAKSMP]); Pwk, _ = await plan(kwk); await done(kwk)
        ww = why_of(Pwk, 'San Mateo Point')
        check("a_weak_break_1_nm_from_san_mateo_point_moves_nothing", kn(Pwk) == GN and not moved(Pwk), (kn(Pwk), moved(Pwk), ww))
        check("and_is_still_said_as_a_fact_in_its_line", any(re.fullmatch(r"1\.\d nm from a weak temperature break", w) for w in ww), ww)
        kmd = await page(known=K5, clear_brk=True, brks=[MODSMP]); Pmd, _ = await plan(kmd); await done(kmd)
        mw = why_of(Pmd, 'San Mateo Point')
        check("a_moderate_break_1_nm_from_san_mateo_point_moves_it_up_to_first", kn(Pmd) == ['San Mateo Point'] + [n for n in GN if n != 'San Mateo Point'] and any(re.fullmatch(r"moved up: a moderate break 1\.\d nm E(NE|SE)?", w) for w in mw), (kn(Pmd), mw))
        check("a_break_2_4_nm_away_moves_nothing", kn(Pf) == GN and not moved(Pf), (kn(Pf), moved(Pf)))
        twin = [dict(K5[1], n='Ground A'), dict(K5[1], n='Ground B')]
        ta = await page(known=twin, clear_brk=True); Pa, _ = await plan(ta); tb = await page(known=twin[::-1], clear_brk=True); Pb2, _ = await plan(tb); await done(ta, tb)
        check("on_a_tie_the_owners_order_decides", Pa and Pb2 and names(Pa, 'all')[:2] == ['Ground A', 'Ground B'] and names(Pb2, 'all')[:2] == ['Ground B', 'Ground A'], (names(Pa, 'all')[:2], names(Pb2, 'all')[:2]))
        ko = await page(known=K5, patches=[sw('rankGrounds')], wx={'Box Canyon': windy9, '*': calm}); Po, _ = await plan(ko); await done(ko)
        check("switch_off_the_owners_order_as_in_v0_32_1", Po and names(Po, 'all')[:5] == GN and not moved(Po), Po and names(Po, 'all')[:5])
        # Salt Creek is inside Dana Point SMCA: wherever the plan names it as a place, the area's rule line goes with it
        RULE = "Dana Point SMCA", "limited take: fish by hook and line or spear (no salmon or swordfish by spear), plus lobster and urchin; nothing else may be taken"
        sw_ = [s for Q in (P, Pw, Pc) for s in (Q or {}).get('spots', []) if s['n'] == 'Salt Creek']
        check("salt_creek_in_where_carries_its_rule_line_in_the_three_reasons_shown", sw_ and all(any(RULE[0] in w and RULE[1] in w for w in s['why'][:3]) for s in sw_), [s['why'][:3] for s in sw_])
        bl = [l for x_ in (t, tw) for l in x_.split('\n') if 'Salt Creek, ' in l and 'nm from the harbor' in l]
        check("every_backup_line_that_names_salt_creek_carries_its_rule_line", bl and all(RULE[0] in l and RULE[1] in l for l in bl), bl)
        # the pinned day itself: Dana Point yellowtail at 15 and 25 nm, the shipped grounds, the day's water, breaks and forecast
        pd = await page(land=None, water=None); pin = {}
        for rng in ('15', '25'):
            Q, _ = await plan(pd, rng=rng); pin[rng] = Q
            L0 = lead(Q); mv = [w for w in (L0 or {}).get('why', []) if w.startswith('moved up')]
            check(f"pinned_day_dana_point_yellowtail_{rng}_nm_leads_with_box_canyon_unless_a_clear_reason_moved_another_up", L0 and (L0['n'] == 'Box Canyon' or mv), (names(Q), L0 and L0['why']))
        check("pinned_day_no_ground_moves_up_for_a_weak_break", all(not re.match(r"moved up: a weak", w) for q in pin.values() for s in (q or {}).get('all', []) for w in s['why']), {r: moved(q) for r, q in pin.items()})
        check("pinned_day_15_and_25_nm_lead_alike", lead(pin['15']) and lead(pin['25']) and lead(pin['15'])['n'] == lead(pin['25'])['n'], (names(pin['15']), names(pin['25'])))
        print('PINNED-DAY DANA POINT', json.dumps({r: [(s['n'], [w for w in s['why'] if w.startswith('moved')]) for s in (q or {}).get('all', []) if s['known']] for r, q in pin.items()}), flush=True)

        # ---- 2. breaks: every break the map draws counts; ranked by strength, the strongest near a named bank shown; never above structure in range
        BRKW = r"\d\.\d\d°F a nm at its sharpest: a (weak|moderate|sharp) break"   # the top word is "sharp" from 0.5°F a nm (Kyle, Dec 13, 10:25 PM; it was "strong" from 0.45)
        def brk_ok(Q):   # the break, if listed, sits below every place that is not a backup, and states its strength in numbers and a word
            a = (Q or {}).get('all', []); bi = [i for i, s in enumerate(a) if s['brk']]
            return all(not s['brk'] for s in a[:bi[0]]) and not any(not s['bk'] and not s['brk'] for s in a[bi[0]:]) and any(re.fullmatch(BRKW, w) for w in a[bi[0]]['why']) if bi else True
        sd = pd; res = {}   # the same pinned-day page
        for port in ('Mission Bay', 'Point Loma'):
            for rng in ('30', '40'):
                Q, tq = await plan(sd, 'Yellowfin tuna', rng, port); res[(port, rng)] = Q; L0 = lead(Q); tag = f"{port.split()[0].lower()}_{rng}"
                # Kyle, Dec 13, 7:02 to 7:05 PM: three weather buoys are known yellowfin grounds; Torrey Pines Outer is in range from both harbors. Kyle, Dec 14, 7:39 AM:
                # "They could be at the outside banks to in and near mexico": a buoy leads only where the water lifts it (a break near it), never by being a buoy, so the
                # lead is on structure toward the Coronados, on 9 Mile Bank, or a buoy whose first reason is the water (it was: toward the Coronados or any buoy ground)
                check(f"pinned_day_yellowfin_from_{tag}_nm_leads_on_structure_toward_the_coronados_on_9_mile_bank_or_a_buoy_the_water_lifted", L0 and not L0['brk'] and (L0['n'] in TOWARD or L0['n'].startswith('9 Mile Bank') or (L0.get('yfg') and re.search(r"break", L0['why'][0]) and any(w.startswith('a known yellowfin ground') for w in L0['why']))), (names(Q), Q and names(Q, 'all')[:6], L0 and L0['why']))
                check(f"pinned_day_{tag}_any_break_is_listed_below_the_structure_with_its_strength", Q and brk_ok(Q), Q and [(s['n'], s['brk'], s['why'][:2]) for s in Q['all']])
                if rng == '40': check(f"pinned_day_{tag}_a_break_the_map_draws_is_still_listed", Q and any(s['brk'] for s in Q['all']), Q and names(Q, 'all'))
        print('PINNED-DAY LEADS', json.dumps({f"{k[0]} {k[1]}": names(v) for k, v in res.items()}), flush=True)
        G = await sd.evaluate("fetch('data/grounds.json').then(r => r.json())"); nob = await page(land=None, water=None, known=[g for g in G['known'] if not any('Yellowfin tuna' == h for v in g['for'].values() for h in v if (g.get('how') or {}).get(h) == 'bonus')])
        for port in ('Mission Bay', 'Point Loma'):
            for rng in ('30', '40'):
                Q, tq = await plan(nob, 'Yellowfin tuna', rng, port); L0 = lead(Q); tag = f"{port.split()[0].lower()}_{rng}"
                # Kyle, Dec 13, 10:25 PM: yellowfin water 300 ft deep, a bank judged by the water around it. 9 Mile Bank (78 and 53 fm tops), which the 480 ft rule left out,
                # is a yellowfin place again and can lead; the Coronados ground stays among the three places
                check(f"pinned_day_without_the_buoy_grounds_yellowfin_from_{tag}_nm_leads_on_structure_toward_the_coronados_or_on_9_mile_bank", L0 and not L0['brk'] and (L0['n'] in TOWARD or L0['n'].startswith('9 Mile Bank')) and any(n in TOWARD for n in names(Q)), (names(Q), Q and names(Q, 'all')[:6]))
        await done(nob)
        so = await page(land=None, water=None, patches=[sw('planBreaks')]); Qo, _ = await plan(so, 'Yellowfin tuna', '40', 'Mission Bay'); await done(so)
        check("switch_off_the_v0_32_1_pick_the_break_31_nm_northwest", lead(Qo) and lead(Qo)['brk'] and re.match(r"Temperature break 3\d nm NW", lead(Qo)['n']), lead(Qo))
        tri = await page(land=None, water=None, brks=[NEAR302, FARNW]); got = {}
        for port in ('Mission Bay', 'Point Loma'):
            for rng in ('30', '40'):
                Q, tq = await plan(tri, 'Yellowfin tuna', rng, port); L0 = lead(Q); got[(port, rng)] = Q and names(Q); tag = f"{port.split()[0].lower()}_{rng}"
                bs = next((s for s in (Q or {}).get('all', []) if s['brk']), None)
                check(f"strong_break_near_the_302_drawn_in_{tag}_structure_still_leads_toward_the_coronados", L0 and not L0['brk'] and L0['n'] in TOWARD, (names(Q), L0))
                check(f"strong_break_near_the_302_drawn_in_{tag}_is_the_break_listed_named_for_its_bank_with_its_strength", bs and re.match(r"Temperature break near (The 302|The 371)", bs['n']) and bs['str'] >= .5 and any(re.fullmatch(BRKW, w) and w.endswith('a sharp break') for w in bs['why']) and any(re.search(r"nm from (The 302|The 371)", w) for w in bs['why']) and brk_ok(Q), bs)
        await done(tri)
        print('STRONG-BREAK LEADS', json.dumps({f"{k[0]} {k[1]}": v for k, v in got.items()}), flush=True)
        try: open('/tmp/plan_followups_leads.json', 'w').write(json.dumps({'pinned': {f"{k[0]} {k[1]}": names(v) for k, v in res.items()}, 'strong': {f"{k[0]} {k[1]}": v for k, v in got.items()}}))
        except OSError: pass   # a note for the person running it; nothing depends on it
        nw = await page(land=None, water=None, brks=[FARNW]); Qn, _ = await plan(nw, 'Yellowfin tuna', '40', 'Mission Bay')
        bn = next((s for s in (Qn or {}).get('all', []) if s['brk']), None)
        check("with_only_the_far_break_strong_structure_in_range_still_leads", lead(Qn) and not lead(Qn)['brk'] and bn and brk_ok(Qn), (lead(Qn), names(Qn), bn))
        Qn3, _ = await plan(nw, 'Yellowfin tuna', '30', 'Mission Bay'); await done(nw)
        check("and_out_of_range_it_is_not_offered", Qn3 and not any(s['brk'] and s['nm'] > 30 for s in Qn3['all']), Qn3 and names(Qn3, 'all')[:5])
        lone = await page(land=None, water=None, brks=[OFFMB]); Ql, _ = await plan(lone, 'Yellowfin tuna', '10', 'Mission Bay'); await done(lone)
        check("with_nothing_else_in_range_a_break_may_lead", lead(Ql) and lead(Ql)['brk'] and not any(not s['brk'] and not s['bk'] for s in Ql['all']), Ql and (names(Ql, 'all'), lead(Ql)))
        nb = await page(known=K5); Bn, _ = await plan(nb, 'Bonito', '30'); yb = await page(known=K5, land=DP_TRIPS + [(0, 'dw', '3/4 Day', 25, [['Bonito', 8, 0, '']])]); By, _ = await plan(yb, 'Bonito', '30'); await done(nb, yb)
        b0 = next((s for s in (Bn or {}).get('all', []) if s['brk']), None); b1 = next((s for s in (By or {}).get('all', []) if s['brk']), None)
        check("the_counts_bonus_for_a_break_is_1_with_5_or_more_in_the_counts", b0 and b1 and b0['n'] == b1['n'] and abs((b1['sc'] - b0['sc']) - 1) < .02, (b0, b1))

        # ---- 3. wahoo
        opts = await sd.eval_on_selector_all("#planFish optgroup", "g => g.map(x => [x.label, [...x.querySelectorAll('option')].map(o => o.value)])")
        # Kyle, Dec 14, 7:44 AM: "Four fish groups everywhere": the Trip plan's picker uses his groups, so wahoo is under Pelagic (it was "Offshore")
        check("wahoo_is_in_the_plans_pelagic_fish", any(lb == 'Pelagic' and 'Wahoo' in o for lb, o in opts), opts)
        hw = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1); W1, tw1 = await plan(hw, 'best', '40', 'Point Loma', offshore=True)
        check("with_9_wahoo_in_the_counts_and_74_degree_water_wahoo_lead_past_15_nm", W1 and W1['pick'] == 'Wahoo' and (W1.get('lead') or {}).get('kind') == 'prized' and W1['spots'], W1 and (W1['pick'], W1.get('lead'), names(W1)))
        check("the_wahoo_plan_has_its_how_to_line_and_the_general_limit", 'Troll fast, 12–16 knots, with wire leaders' in tw1 and 'CDFW has no wahoo rule of its own' in tw1 and not W1.get('with'), tw1[-700:])
        wl = [await hw.evaluate("([a, b]) => { const d = sfcT.plan.landDist(a, b); return d ? d.main : null; }", [s['lat'], s['lon']]) for s in (W1 or {}).get('spots', [])]
        check("no_wahoo_place_is_offered_inside_5_nm_of_the_mainland", W1 and W1['spots'] and all(d is not None and d >= 5 for d in wl), W1 and [(s['n'], round(s['nm'], 1), d and round(d, 1)) for s, d in zip(W1['spots'], wl)])
        await done(hw)
        cw = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=64); W2, _w2 = await plan(cw, 'best', '40', 'Point Loma', offshore=True)
        check("with_the_counts_but_64_degree_water_wahoo_are_not_the_prized_lead_the_counts_alone_name_them", W2 and not W2.get('lead') and 'from today’s water' not in _w2, W2 and (W2['pick'], W2.get('lead')))
        fw = await page(land=PL_TRIPS(('Wahoo', 3, 0), ('Yellowfin tuna', 40, 0)), water=74); W3, _ = await plan(fw, 'best', '40', 'Point Loma', offshore=True); await done(fw)
        check("with_3_wahoo_in_the_counts_yellowfin_lead_not_wahoo", W3 and W3['pick'] == 'Yellowfin tuna', W3 and W3['pick'])
        Wp, _ = await plan(sd, 'best', '60', 'Point Loma', offshore=True)
        check("pinned_day_no_wahoo_in_the_counts_no_wahoo_in_the_best_bet", Wp and Wp['pick'] != 'Wahoo' and 'Wahoo' not in (Wp.get('alts') or []), Wp and (Wp['pick'], Wp.get('alts')))
        hot = await page(water=80); Wh, _ = await plan(hot, 'Wahoo', '60', 'Point Loma'); Wc, _ = await plan(cw, 'Wahoo', '60', 'Point Loma'); await done(hot, cw)
        check("at_80_degrees_no_wahoo_place_is_marked_down_as_too_warm", Wh and Wh['all'] and not any('warmer' in w for s in Wh['all'] for w in s['why']) and any('right in' in w for w in Wh['all'][0]['why']), Wh and Wh['all'][:1])
        check("at_64_degrees_the_wahoo_plan_says_cooler", Wc and Wc['all'] and any('cooler than' in w for w in Wc['all'][0]['why']), Wc and Wc['all'][:1])
        jan = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1, now=datetime.datetime(2027, 1, 15, 20, 15, tzinfo=UTC)); jl = await page(land=PL_TRIPS(('Wahoo', 9, 0)), water=74, chl=.1, now=datetime.datetime(2027, 7, 15, 19, 15, tzinfo=UTC))
        Wj, _ = await plan(jan, 'best', '40', 'Point Loma', offshore=True); Wl, _ = await plan(jl, 'best', '40', 'Point Loma', offshore=True); await done(jan, jl)
        check("no_month_rule_wahoo_lead_in_january_and_july_alike", Wj and Wl and Wj['pick'] == Wl['pick'] == 'Wahoo', (Wj and Wj['pick'], Wl and Wl['pick']))

        # ---- 4. the bait line
        sq = await page(known=K5, bait={'Dana Point Harbor': (['Squid', '3-5 inch Anchovy'], '2026-12-11T07:30:00-08:00')}); S1, ts1 = await plan(sq)
        check("squid_on_this_harbors_barge_the_line_says_so_and_names_the_report", S1 and (S1.get('baitLine') or {}).get('k') == 'squid' and re.search(r"🦑 Bait stop: the Dana Point bait barge lists squid, as of 7:30 AM \(Everingham Bros\. Bait Co\.\)", S1['baitLine'].get('txt', '')) and re.search(r"(?m)^\s*Bait stop: the Dana Point bait barge lists squid", ts1), (S1 and S1.get('baitLine'), ts1[:900]))
        # v0.35.0: on screen the squid's drawing takes the emoji's place (the shared plan keeps the emoji)
        sqart = await sq.evaluate("[...document.querySelectorAll('#planOut li')].filter(li => /Bait stop/.test(li.textContent)).map(li => { const i = li.firstElementChild; return i && i.matches('img.fishart') ? i.alt : null; })")
        check("the_squid_line_on_screen_starts_with_the_squids_drawing_not_an_emoji", sqart == ["Squid"], sqart)
        So, tso = await plan(sq, 'Calico bass'); await done(sq)
        check("squid_is_said_for_any_fish", So and (So.get('baitLine') or {}).get('k') == 'squid', So and So.get('baitLine'))
        oth = await page(known=K5, bait={'Mission Bay': (['Squid'], '2026-12-11T07:30:00-08:00')}); S2, ts2 = await plan(oth); await done(oth)
        check("squid_at_another_harbors_barge_is_not_this_harbors", S2 is not None and not S2.get('baitLine') and 'Bait stop' not in ts2, S2 and S2.get('baitLine'))
        old = await page(known=K5, bait={'Dana Point Harbor': (['Squid'], '2026-12-07T07:30:00-08:00')}); S3, _ = await plan(old); await done(old)
        check("a_squid_report_4_days_old_says_nothing", S3 is not None and not S3.get('baitLine'), S3 and S3.get('baitLine'))
        und = await page(known=K5, bait={'Dana Point Harbor': (['Squid'], None)}); S4, ts4 = await plan(und); await done(und)
        check("a_squid_report_with_no_date_says_nothing", S4 is not None and not S4.get('baitLine') and 'Bait stop' not in ts4, S4 and S4.get('baitLine'))
        mk = await page(known=[K5[4]]); M1, tm1 = await plan(mk)
        bl = (M1 or {}).get('baitLine') or {}; L1 = lead(M1)
        f_, o_ = off_run(HARBOR, (L1['lat'], L1['lon']), (bl['lat'], bl['lon'])) if bl.get('lat') and L1 else (None, 99)
        check("mackerel_names_charted_structure_on_the_run_to_the_first_place", bl.get('k') == 'mackerel' and L1['n'] == 'San Mateo Point' and o_ <= 1.0 and 0 <= f_ <= 1 and 'Wheeler North Reef' in bl.get('n', '') and 'mackerel often hold on structure like Wheeler North Reef' in tm1 and 'Not a promise they’re there.' in tm1, (bl, L1, f_, o_))
        mpa = await mk.evaluate("([a, b]) => sfcT.num.mpaAt(a, b)", [bl.get('lat', 0), bl.get('lon', 0)]) if bl.get('lat') else 'none'
        check("and_it_is_outside_every_reserve", mpa is None, mpa)
        # a bait stop is shallow structure: never a wreck hundreds of feet down (the pinned day's San Diego yellowfin plans named a charted wreck in 716 ft)
        dp_ = sd; deep = []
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

        # ---- 5. every line that names a place in Mexican waters or inside a protected area carries that place's note, or does not name it
        async def notes_ok(pg, Q, txt):
            bad, seen_ = [], 0
            L_ = txt.split('\n'); places = (Q or {}).get('spots', []) + [x for x in (Q or {}).get('backups', []) if x.get('n')]
            for s in places:
                mx = await pg.evaluate("p => sfcT.plan.mex(p[0], p[1])", [s['lat'], s['lon']]); mp = await pg.evaluate("p => sfcT.num.mpaAt(p[0], p[1])", [s['lat'], s['lon']])
                need = (['Mexican waters'] if mx else []) + ([mp['name']] if mp else [])
                if not need: continue
                seen_ += 1
                for i, l in enumerate(L_):
                    if s['n'] not in l: continue
                    whole = l + ' ' + L_[i + 1] if l.startswith(s['n']) and i + 1 < len(L_) else l   # a Where entry: its name, then its reasons on the next line
                    if not all(n in whole for n in need): bad.append((s['n'], need, l[:160]))
            return seen_, bad
        nt = []
        for pg_, fish_, rng_, port_ in ((sd, 'Wahoo', '60', 'Point Loma'), (sd, 'Yellowtail', '40', 'Point Loma'), (sd, 'Yellowfin tuna', '30', 'Mission Bay'), (sd, 'Yellowtail', '10', 'Dana Point Harbor')):
            Qx, tx = await plan(pg_, fish_, rng_, port_); nt.append((f"{port_} {fish_} {rng_}",) + await notes_ok(pg_, Qx, tx))
        sc1 = await page(known=[K5[2]]); Qs, ts = await plan(sc1); nt.append(('Salt Creek alone',) + await notes_ok(sc1, Qs, ts))
        sc2 = await page(known=[K5[2]], bait={'Dana Point Harbor': (['Squid'], '2026-12-11T07:30:00-08:00')}); Qs2, ts2_ = await plan(sc2); nt.append(('Salt Creek alone, squid',) + await notes_ok(sc2, Qs2, ts2_)); await done(sc1, sc2)
        check("every_line_naming_a_place_in_mexican_waters_or_a_protected_area_carries_its_note", all(not b for _, _, b in nt), [x for x in nt if x[2]])
        check("and_the_plans_walked_reach_both_kinds_of_place", sum(n for _, n, _ in nt) >= 4 and lead(Qs) and lead(Qs)['n'] == 'Salt Creek', [(a, n) for a, n, _ in nt])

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
