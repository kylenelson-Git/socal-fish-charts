"""Trip plan rules (plans/requirements/trip-plan-rules.md; the owner's decisions of Dec 13, 2026, chosen as the next build at 10:28 PM).
What this file holds the planner to, on the pinned data with the clock fixed (the water, its color and the current pinned where a rule needs it):
  R1. a sharp temperature or water-color break near a bank or high spot is the biggest single lift (Kyle, 3:13 PM): breaks are weak under 0.33°F a nm,
      moderate from 0.33, sharp from 0.5; a color break counts on its own (moderate 1.33x a nm, sharp 1.5x) only where its clear side is 0.25 mg/m³ or
      under; near a bank means full credit within 1 nm, fading to none at 3 nm; away from a bank a break lifts half of what it did in v0.35.0;
  R2. current counts along the coast in water under 400 ft, much less offshore (3:15 PM); slack adds nothing;
  R3. yellowfin: 4 regular miles (3.48 nm) from the mainland and 300 ft with no slack, a bank or high spot judged by the deepest water within 1 nm;
      Box Canyon a rare exception, scored low, only in yellowfin water; the Green Beach Offshore, Torrey Pines Outer and San Clemente Basin buoys known
      yellowfin grounds that add to the score; San Clemente Basin only when the trip's range reaches it;
  R4. anything that sets counts beside the water counts the Pelagic group and white seabass only (1:09 PM).
Kyle's answers of Dec 14 (7:37 to 7:50 AM; plans/requirements/trip-plan-rules.md, "Kyle's answers, Dec 14"):
  F1. San Diego yellowfin "could be at the outside banks to in and near mexico" (7:39): a buoy ground never leads by being a buoy; the banks, the
      Coronados and the Mexican side near the border are equal candidates and the water decides (a buoy's lift counts only with a break or color line
      within 3 nm, and is smaller than any break on a bank);  F2. "Pelagics only when targeting pelagics": the counts-and-water blend;
  F3. island shores under 400 ft are coast for current, at full weight;  F4. San Clemente Basin from Dana Point "when the trip reaches it";
  F5. skipjack follows yellowfin's rule (4 regular miles, 300 ft);  F6. the words say "a known yellowfin ground".
Words: the first reason names the rule that lifted a place; a layer that couldn't be read is said; never go, no-go or safe; nothing says where boats fished.
The deploy runs this on the minified build: nothing here depends on app.js's exact text except the switch's name.
    python3 tools/run_gate.py --only test_plan_rules.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_rules.py)"""
import asyncio, base64, datetime, json, math, re, sys
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
from target_species import enable_targets
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # where the gate starts the clock: 12:15 PM in San Diego on the pinned day
fails, passes, why = [], 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); why.append(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}"); print(why[-1], flush=True)
near = lambda a, b, e=1e-3: a is not None and b is not None and abs(a - b) <= e
KM = math.cos(math.radians(32.63))
NINE_N = (32.63427, -117.42855)    # 9 Mile Bank (north end), data/spots.json: about 78 fm on top, 9.6 nm off the mainland
THE182 = (32.69005, -117.70775)    # The 182
THE43 = (32.6546, -117.97207)      # The 43 (43 Fathom Spot): about 46 fm (276 ft) on top, deep water around it
BOX = (33.2795, -117.5747)
# breaks drawn into the pinned map (north-south lines, the water west of each dT°F warmer over a strip w° wide), as in tools/test_plan_followups.py
B_NINE = dict(lon=round(NINE_N[1] + 0.5 / (60 * KM), 4), lat0=32.60, lat1=32.67, dT=2.0, w=0.12)    # 0.5 nm east of 9 Mile Bank (north end)
B_182 = dict(lon=round(THE182[1] + 2.0 / (60 * KM), 4), lat0=32.66, lat1=32.72, dT=2.0, w=0.12)     # 2 nm east of The 182
TP = (32.933, -117.391)            # Torrey Pines Outer buoy (46225), a known yellowfin ground
B_TP = dict(lon=round(TP[1] + 0.5 / (60 * math.cos(math.radians(TP[0]))), 4), lat0=32.90, lat1=32.97, dT=2.0, w=0.12)   # 0.5 nm east of the Torrey Pines buoy
SDBANKS = ('Coronado Escarpment', 'Coronado Canyon', '9 Mile Bank (south end)', '9 Mile Bank (north end)')   # the outside banks, the Coronados and the Mexican side near the border
PELAGIC = {'Yellowtail', 'Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Skipjack', 'Bonito', 'Barracuda', 'Dorado', 'Wahoo', 'Striped marlin', 'Swordfish', 'Opah', 'Thresher shark', 'Mako shark', 'Chinook salmon', 'Coho salmon', 'White seabass'}
def counts(fish):   # one day of 3/4-day counts at a landing in Point Loma (made-up boat), for the counts-and-water blend
    return {**LAND, 'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}], 'landings': [{'id': 'hm', 'n': 'Test Landing', 'port': 'pl', 'city': 'San Diego', 'src': 'sd'}],
            'trips': [{'d': '2026-12-10', 'l': 'hm', 'b': 'Test Boat', 't': '3/4 Day', 'a': 40, 'f': [[n, k, 0, ''] for n, k in fish]}]}
B_OPEN = dict(lon=-117.432, lat0=32.735, lat1=32.765, dT=2.0, w=0.08)   # open water 8.5 nm off the mainland in 1,400 ft, no named place within 6 nm
OPEN_MARK = {'name': 'Open water test', 'lat': 32.75, 'lon': round(-117.432 + 0.5 / (60 * KM), 4), 'type': 'pin'}   # 0.5 nm east of that break
BANNED = [r"no[- ]?go", r"go for it", r"good day", r"\bsafe\b", r"\bunsafe\b", r"should go", r"don['’]t go", r"\bgo\b"]
FLEET = [r"\bfleet\b", r"where the (sport)?boats", r"(sport)?boats (are|were|have been) (fishing|working|sitting|at|on|off|near)", r"landings? (is|are|were) fishing", r"squid (boat|fleet)", r"commercial"]
def words(text, pats): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in pats if re.search(w, t, re.I)]
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(90)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
LAND = {'v': 1, 'built': '2026-12-10T19:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test', 'srcs': [], 'ports': [], 'landings': [], 'trips': [], 'have': {}}   # no counts: the plans are the water's alone
def add_breaks(j, specs):   # the pinned map with breaks drawn in: each a line in "brk", and the temperature grid stepped across it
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
def uv(kn, deg=330):   # a current of kn knots toward deg (330: uphill on this coast), as the radar's u, v in m/s
    m = kn / 1.94384; return {'u': m * math.sin(math.radians(deg)), 'v': m * math.cos(math.radians(deg))}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pages = []; seen = []
        async def page(brks=(), clear_brk=False, marks=None, known=None, patch=None, land=LAND):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []; pages.append(pg)
            pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            if brks or clear_brk:
                async def appj(route):
                    resp = await route.fetch(); j = json.loads(await resp.text())
                    if clear_brk: j['brk'] = []   # no breaks on the map but the ones the test draws
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(add_breaks(j, brks)))
                await pg.route("**/data/app.json*", appj)
            if known is not None:
                async def grounds(route):
                    resp = await route.fetch(); j = json.loads(await resp.text()); j['known'] = known(j['known'])
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
                await pg.route("**/data/grounds.json*", grounds)
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text(); body, n = re.subn(patch[0], patch[1], body, count=1)
                    if n != 1: pg.errs.append(f"switch not found in app.js as served: {patch[0]}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');" + (f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps(marks))});" if marks else ''))
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            await fix(pg); return pg
        async def fix(pg, t=70, chl=0.5, **more):   # the water pinned: °F, color (mg/m³), and whatever else the case needs (tAt, chlAt, curAt, cbrk, noChl, noCur)
            await pg.evaluate("o => sfcT.plan.fix(o)", {'t': t, 'chl': chl, 'cur': {'u': .1, 'v': .1}, 'wx': {}, **more})
        async def plan(pg, fish='Yellowfin tuna', rng='30', port='Point Loma'):
            await pg.evaluate("v => { const s = document.querySelector('#port'); if (s.value !== v || !sfcT.home.portSet()) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }", pg.ports[port]); await pg.wait_for_timeout(500)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, ''
            await pg.wait_for_timeout(300); P = await pg.evaluate("sfcT.plan.last()"); txt = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)"); seen.append('\n'.join(l for l in txt.split('\n') if '📋' not in l)); return P, txt
        async def done(*pgs):
            for q in pgs: await q.context.close()
        one = lambda P, n: next((s for s in (P or {}).get('all', []) if s['n'] == n), None)
        names = lambda P: [s['n'] for s in (P or {}).get('all', [])]
        idx = lambda P, n: names(P).index(n) if n in names(P) else 10 ** 6
        lf = lambda s, k: ((s or {}).get('lf') or {}).get(k)
        async def ev(pg_, expr, arg=None):   # a test hook that may not exist (the build before these rules): None, so each check fails on its own
            try: return await pg_.evaluate(expr, arg)
            except Exception as e: print(f"hook failed: {str(e)[:120]}"); return None

        pg = await page()
        # ---- the numbers, as Kyle set them
        check("rules_switch_is_on", await ev(pg, "sfcT.plan.rules.on()") is True)
        bw = [await ev(pg, "g => sfcT.plan.rules.brkWord(g)", g) for g in (.22, .32, .33, .49, .5, .8)]
        check("break_thresholds_weak_under_0_33_moderate_from_0_33_sharp_from_0_5_degF_a_nm", bw == ['weak', 'weak', 'moderate', 'moderate', 'sharp', 'sharp'], bw)
        bf = [await ev(pg, "d => sfcT.plan.rules.bankF(d)", d) for d in (0, .5, 1, 1.5, 2, 2.5, 3, 4)]
        check("bank_distance_full_within_1_nm_fading_to_none_at_3_nm", all(near(a, e) for a, e in zip(bf, (1, 1, 1, .75, .5, .25, 0, 0))), bf)
        cb = {k: await ev(pg, "([a, b]) => sfcT.plan.rules.colorBreak(a, b)", v) for k, v in {'sharp': [.15, .5], 'green': [.3, 1.0], 'moderate': [.2, .4], 'edge': [.25, .6], 'drawn': [.2, .22]}.items()}
        check("color_break_sharp_at_1_5x_a_nm_with_the_clear_side_under_0_25", (cb['sharp'] or {}).get('w') == 'sharp', cb['sharp'])
        check("color_break_moderate_between_1_33x_and_1_5x_a_nm", (cb['moderate'] or {}).get('w') == 'moderate', cb['moderate'])
        check("color_break_with_its_clear_side_over_0_25_does_not_count", cb['green'] is None, cb['green'])
        check("color_break_clear_side_exactly_0_25_counts", (cb['edge'] or {}).get('w') == 'sharp', cb['edge'])
        check("a_drawn_color_line_is_at_least_moderate", (cb['drawn'] or {}).get('w') == 'moderate', cb['drawn'])
        cl = [await ev(pg, "a => sfcT.plan.rules.curLift(...a)", a) for a in ([.6, 200, 2], [.3, 200, 2], [.05, 200, 2], [1.2, 200, 2], [.6, 600, 2], [.6, 200, 8], [.6, 399, 5], [.6, 400, 2])]
        check("current_along_the_coast_under_400_ft_full_weight_slack_nothing_growing_from_0_1_to_a_cap_at_0_6_kn", all(near(a, e) for a, e in zip(cl[:4], (.6, .24, 0, .6))), cl[:4])
        check("current_offshore_at_400_ft_or_deeper_or_past_5_nm_a_quarter", all(near(a, e) for a, e in zip(cl[4:], (.15, .15, .6, .15))), cl[4:])
        fwa = (await ev(pg, "sfcT.plan.fishWhere()")) or {}; fw = fwa.get('Yellowfin tuna') or {}
        check("yellowfin_4_regular_miles_out_3_48_nm_and_300_ft_with_no_slack", near(fw.get('off'), 4 * 1609.344 / 1852) and fw.get('floor') == 300 and not fw.get('min'), fw)
        sk = fwa.get('Skipjack') or {}   # F5 (Kyle, Dec 14, 7:40 AM): skipjack follows yellowfin's rule; it was 8 nm and 600 ft
        check("skipjack_follows_yellowfin_4_regular_miles_and_300_ft", near(sk.get('off'), 4 * 1609.344 / 1852) and sk.get('floor') == 300 and not sk.get('min'), sk)
        cf = await ev(pg, "sfcT.plan.rules.countFish()")
        check("counts_against_water_only_the_pelagic_group_and_white_seabass", sorted(cf or []) == sorted(['Yellowtail', 'Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Skipjack', 'Bonito', 'Barracuda', 'Dorado', 'Wahoo', 'Striped marlin', 'Swordfish', 'Opah', 'Thresher shark', 'Mako shark', 'Chinook salmon', 'Coho salmon', 'White seabass']), cf)
        bk = [await ev(pg, "t => sfcT.plan.rules.isBank(t)", t) for t in ('9 Mile Bank (north end)', 'The 182', 'Coronado Escarpment', 'La Jolla Canyon', 'Mackerel Bank (Emery Knoll)', 'Point Loma kelp', 'Charted wreck', 'Open water test pin')]
        check("a_bank_or_high_spot_is_named_so_kelp_wrecks_and_marks_without_the_word_are_not", bk == [True] * 5 + [False] * 3, bk)

        # ---- R3: statute miles, on the pinned chart: walk west from the beach at Del Mar until 3.3 and 3.6 nm off the mainland
        pts = (await ev(pg, "() => { const o = []; for (let lo = -117.27; lo > -117.40; lo -= .0005) { const d = sfcT.plan.landDist(32.95, lo); if (d) o.push([lo, d.main]); } return o; }")) or []
        a33 = next((lo for lo, m in pts if m >= 3.3), None); a36 = next((lo for lo, m in pts if m >= 3.6), None); a345 = next((lo for lo, m in pts if m >= 3.40), None)
        fits = lambda lo: ev(pg, "lo => sfcT.plan.fits('Yellowfin tuna', 32.95, lo)", lo)
        check("yellowfin_3_3_nm_off_the_mainland_is_inside_4_regular_miles", a33 is not None and await fits(a33) is False, a33)
        check("yellowfin_3_4_nm_off_is_still_inside", a345 is not None and await fits(a345) is False, a345)
        check("yellowfin_3_6_nm_off_is_past_4_regular_miles_it_was_ruled_out_at_8_nm", a36 is not None and await fits(a36) is True, a36)
        # ---- R3: the 300 ft floor, a bank judged by the water within 1 nm of its mark
        f43 = [await ev(pg, "a => sfcT.plan.rules.floorFt(...a)", a) for a in ([*THE43, ''], [*THE43, 'The 43 (43 Fathom Spot)'])]
        check("the_43_a_fathom_spot_is_judged_by_the_deepest_water_within_1_nm", f43[1] is not None and f43[1] >= 300 and f43[1] >= (f43[0] or 0), f43)
        # a mark of the person's own 5 nm out in about 250 ft is dropped for yellowfin; one in 320 ft or more is kept
        found = (await ev(pg, """() => { let sh = null, dp = null;   // the first place 4 nm or more off the mainland in 245-290 ft (inside the old 0.8 slack of 300), and one in 320-600 ft, from Point Loma to San Onofre
          for (let la = 32.62; la <= 33.45 && !(sh && dp); la += .02) for (let lo = -117.22; lo > -117.75; lo -= .004) { const d = sfcT.plan.landDist(la, lo); if (!d || d.main < 4) continue; if (d.main > 7) break;
            const m = sfcT.num.depthM(la, lo); if (m == null) continue; const ft = m * 3.28084; if (!sh && ft >= 245 && ft <= 290) sh = [+la.toFixed(3), +lo.toFixed(3), +ft.toFixed(0)]; if (!dp && ft >= 320 && ft <= 600) dp = [+la.toFixed(3), +lo.toFixed(3), +ft.toFixed(0)]; }
          return { sh, dp }; }""")) or {}
        shallow, deep = found.get('sh'), found.get('dp')
        check("the_pinned_chart_has_both_test_places_4_nm_or_more_off_the_mainland", shallow is not None and deep is not None, found)
        await done(pg)

        mk = [{'name': 'Test shallow', 'lat': (shallow or [0, 0])[0], 'lon': (shallow or [0, 0])[1], 'type': 'pin'}, {'name': 'Test deep', 'lat': (deep or [0, 0])[0], 'lon': (deep or [0, 0])[1], 'type': 'pin'}, OPEN_MARK]
        # ---- R1 on drawn breaks: a sharp break 0.5 nm from 9 Mile Bank (north end), the same 0.5 nm from a mark in open water, one 2 nm from The 182
        br = await page(brks=[B_NINE, B_OPEN, B_182], clear_brk=True, marks=mk)
        P, tx = await plan(br, rng='30')
        nine, opn, t182 = one(P, '9 Mile Bank (north end)'), one(P, 'Open water test'), one(P, 'The 182')
        P60, _ = await plan(br, rng='60')
        check("depth_floor_a_mark_4_nm_out_in_about_250_ft_is_not_offered_for_yellowfin", P60 is not None and shallow and 'Test shallow' not in names(P60), (shallow, names(P60)[:12]))
        check("depth_floor_a_mark_4_nm_out_in_320_ft_or_more_is_offered", deep and 'Test deep' in names(P60), (deep, names(P60)[:12]))
        check("sharp_break_within_1_nm_of_a_bank_lifts_2_5_more_than_good_water_alone", nine and near(lf(nine, 'brk'), 2.5) and lf(nine, 'bank') is True, nine)
        check("and_the_first_reason_says_so_with_the_water_either_side", nine and re.fullmatch(r"Sharp temperature break \(71–73\.5°F\) (across|0\.\d nm from) 9 Mile Bank \(north end\)", nine['why'][0] or ''), nine and nine['why'])
        check("the_same_break_away_from_a_bank_lifts_half_what_v0_35_did", opn and near(lf(opn, 'brk'), .5 * (3 - .5) / 3, .02) and lf(opn, 'bank') is False, opn)
        check("break_on_the_bank_ranks_above_the_same_break_in_open_water", nine and opn and idx(P, '9 Mile Bank (north end)') < idx(P, 'Open water test') and nine['sc'] > opn['sc'], (names(P)[:8], nine and nine['sc'], opn and opn['sc']))
        check("a_sharp_break_2_nm_from_a_bank_gets_half_credit", t182 and near(lf(t182, 'brk'), 1.25, .03), t182)
        brk = next((s for s in P['all'] if s.get('brk')), None) if P else None
        check("a_bare_break_place_still_appears_below_the_break_on_a_bank", brk and idx(P, brk['n']) > idx(P, '9 Mile Bank (north end)'), brk and (brk['n'], names(P)[:10]))
        P40, _ = await plan(br, rng='40')
        check("the_43_whose_top_is_276_ft_is_offered_for_yellowfin_judged_by_the_water_around_it", 'The 43 (43 Fathom Spot)' in names(P40), names(P40)[:15])
        # ---- R2 on the same page: one current everywhere, then slack
        await fix(br, curAt=[[32.7, -117.5, 80, uv(.6)]]); Pc, tc = await plan(br, 'Calico bass', '15', 'Mission Bay')
        ins = [s for s in (Pc or {}).get('all', []) if lf(s, 'ft') is not None and lf(s, 'ft') < 400 and lf(s, 'main') is not None and lf(s, 'main') <= 5]
        check("current_0_6_kn_adds_0_6_to_every_place_under_400_ft_along_the_coast", ins and all(near(lf(s, 'cur'), .6) for s in ins), [(s['n'], s.get('lf')) for s in ins[:4]])
        check("and_says_so_in_words", any('Current 0.6 kn uphill: moving water helps along the coast' in s['why'] for s in ins), [s['why'] for s in ins[:2]])
        # offshore: 400 ft or deeper, or more than 5 nm from any shore (Kyle, Dec 14, 7:39 AM: an island's shore is coast too; it was 5 nm from the mainland)
        Py, _ = await plan(br, rng='30'); offs = [s for s in (Py or {}).get('all', []) if s.get('lf') and (lf(s, 'ft') is None or lf(s, 'ft') >= 400 or (lf(s, 'shore') or 0) > 5)]
        check("offshore_the_same_current_adds_a_quarter", offs and all(near(lf(s, 'cur'), .15) for s in offs), [(s['n'], s.get('lf')) for s in offs[:4]])
        await fix(br, curAt=[[32.7, -117.5, 80, uv(0)]]); Ps, _ = await plan(br, 'Calico bass', '15', 'Mission Bay')
        check("slack_adds_nothing", Ps and Ps['all'] and all(not lf(s, 'cur') for s in Ps['all']), Ps and [(s['n'], s.get('lf')) for s in Ps['all'][:3]])
        a0 = ins[0] if ins else None
        if a0:   # two places equal but for the current: the one with moving water gains 0.6
            await fix(br, curAt=[[a0['lat'], a0['lon'], .05, uv(.6)], [32.7, -117.5, 80, uv(0)]]); Pm, _ = await plan(br, 'Calico bass', '15', 'Mission Bay')
            m1, s1 = one(Pm, a0['n']), one(Ps, a0['n'])
            check("the_place_with_moving_water_scores_0_6_over_the_same_place_slack", m1 and s1 and near(m1['sc'] - s1['sc'], .6, .002), (m1 and m1['sc'], s1 and s1['sc']))
        await fix(br, noCur=True, noChl=True); Pn, tn = await plan(br, rng='30')
        check("no_current_reading_ranks_without_it_and_says_so", Pn and Pn['all'] and 'No current reading here today; ranked without it.' in tn and all(lf(s, 'cur') is None for s in Pn['all']), (Pn and Pn.get('miss'), tn[-400:]))
        check("no_color_reading_ranks_on_temperature_and_says_so", 'No water-color reading today' in tn and 'ranked on temperature only' in tn, Pn and Pn.get('miss'))
        await done(br)

        # ---- R1, color: a color-break line drawn 0.5 nm east of 9 Mile Bank (north end), no temperature breaks; the water 1 nm either side pinned
        cbl = [[[B_NINE['lon'], round(32.60 + k * .005, 4)] for k in range(15)]]
        W, E = [32.635, round(B_NINE['lon'] - 1 / (60 * KM), 4)], [32.635, round(B_NINE['lon'] + 1 / (60 * KM), 4)]
        cp = await page(clear_brk=True)
        res = {}
        for k, (w, e) in {'sharp': (.15, .5), 'green': (.3, 1.0), 'moderate': (.2, .4)}.items():
            await fix(cp, cbrk=cbl, chlAt=[[*W, .9, w], [*E, .9, e]]); Q, tq = await plan(cp, rng='30'); res[k] = one(Q, '9 Mile Bank (north end)')
        check("sharp_color_break_on_a_bank_counts_on_its_own_with_no_temperature_break", res['sharp'] and near(lf(res['sharp'], 'cbrk'), 2.5) and not lf(res['sharp'], 'brk'), res['sharp'])
        check("and_its_first_reason_names_the_color_break", res['sharp'] and re.fullmatch(r"Sharp water color break (across|0\.\d nm from) 9 Mile Bank \(north end\): green to (clear blue|blue-green)", res['sharp']['why'][0]), res['sharp'] and res['sharp']['why'])
        check("moderate_color_break_on_a_bank_lifts_0_6_of_that", res['moderate'] and near(lf(res['moderate'], 'cbrk'), 1.5), res['moderate'])
        check("a_color_break_whose_clear_side_is_over_0_25_lifts_nothing", res['green'] and lf(res['green'], 'cbrk') is None and not any('color break' in w for w in res['green']['why']), res['green'])
        await done(cp)

        # ---- R3: Box Canyon and the buoys, on the shipped grounds file
        gp = await page()
        await fix(gp, t=70); D1, td = await plan(gp, rng='15', port='Dana Point Harbor')
        box, green = one(D1, 'Box Canyon'), one(D1, 'Green Beach Offshore buoy (46277)')
        check("box_canyon_is_offered_for_yellowfin_from_dana_point_in_70_degree_water", box and box.get('exc') and not box.get('known'), names(D1)[:8])
        check("as_a_rare_exception_in_words", box and box['why'][0] == 'Box Canyon: closer in than yellowfin usually are, but a known exception', box and box['why'])
        check("scored_low_below_the_known_buoy_and_never_first", box and green and box['sc'] < green['sc'] and D1['spots'] and D1['spots'][0]['n'] != 'Box Canyon', (box and box['sc'], green and green['sc'], [s['n'] for s in (D1 or {}).get('spots', [])]))
        # F1 (Kyle, Dec 14, 7:39 AM; it added 1.0 wherever yellowfin could be): on the pinned day a break sits within 3 nm of the buoy, so its lift counts: 0.3
        check("green_beach_buoy_is_a_known_yellowfin_ground_that_adds_0_3_with_a_break_near", green and green.get('yfg') and near(lf(green, 'known'), .3) and any(w.startswith('a known yellowfin ground:') for w in green['why']), green)
        await fix(gp, t=70, tAt=[[*BOX, 1.5, 66.0]]); D2, _ = await plan(gp, rng='15', port='Dana Point Harbor')
        check("box_canyon_is_not_offered_for_yellowfin_in_66_degree_water", D2 is not None and 'Box Canyon' not in names(D2) and 'Green Beach Offshore buoy (46277)' in names(D2), names(D2)[:8])
        await fix(gp, t=70); M1, _ = await plan(gp, rng='15', port='Mission Bay'); tp = one(M1, 'Torrey Pines Outer buoy (46225)')
        check("torrey_pines_outer_buoy_is_offered_from_mission_bay", tp and tp.get('yfg') and not tp.get('known'), names(M1)[:8])
        S40, _ = await plan(gp, rng='40'); S60, _ = await plan(gp, rng='60')
        check("san_clemente_basin_buoy_is_not_offered_when_the_range_falls_short", S40 is not None and 'San Clemente Basin buoy (46086)' not in names(S40), names(S40)[:10])
        check("and_is_offered_when_the_trips_range_reaches_it", 'San Clemente Basin buoy (46086)' in names(S60), names(S60)[:12])
        # F4 (Kyle, Dec 14, 7:39 AM: "Yes, when the trip reaches it"; it was not listed for Dana Point): about 60 nm from Dana Point Harbor
        D50, _ = await plan(gp, rng='50', port='Dana Point Harbor'); D70, _ = await plan(gp, rng='70', port='Dana Point Harbor')
        check("san_clemente_basin_is_not_offered_from_dana_point_when_the_range_falls_short", D50 is not None and 'San Clemente Basin buoy (46086)' not in names(D50), names(D50)[:10])
        check("san_clemente_basin_is_offered_from_dana_point_when_the_trip_reaches_it", D70 is not None and 'San Clemente Basin buoy (46086)' in names(D70) and one(D70, 'San Clemente Basin buoy (46086)').get('yfg'), names(D70)[:14])
        G = await gp.evaluate("fetch('data/grounds.json').then(r => r.json())"); scb = next((g for g in G['known'] if g['n'].startswith('San Clemente Basin')), {})
        check("the_grounds_file_lists_san_clemente_basin_for_dana_point", 'Yellowfin tuna' in (scb.get('for') or {}).get('Dana Point Harbor', []), scb.get('for'))
        await done(gp)
        nb = await page(known=lambda k: [g for g in k if 'buoy' not in g['n']]); M0, _ = await plan(nb, rng='15', port='Mission Bay'); await done(nb)
        tp0 = one(M0, 'Torrey Pines Outer buoy (46225)')
        check("without_the_buoy_grounds_in_the_file_there_is_no_buoy_place", tp and tp0 is None and M0 is not None, (tp and tp['sc'], names(M0)[:6]))
        # ---- F1: San Diego yellowfin with no break anywhere (the same 70°F water everywhere): the buoys are known grounds, said in words, and lead nothing by it
        un = await page(clear_brk=True); await fix(un, t=70, noChl=True)
        for port, rng in (('Point Loma', '30'), ('Point Loma', '60'), ('Mission Bay', '30')):
            U, _ = await plan(un, rng=rng, port=port); a = (U or {}).get('all', []); bu = [s for s in a if s.get('yfg')]; tag = f"{port.split()[0].lower()}_{rng}"
            check(f"no_break_anywhere_a_buoy_does_not_lead_yellowfin_from_{tag}_nm", a and not a[0].get('yfg') and bu, [(s['n'], round(s['sc'], 2)) for s in a[:6]])
            check(f"no_break_anywhere_the_buoy_adds_nothing_but_is_still_a_known_yellowfin_ground_from_{tag}_nm", bu and all(not lf(s, 'known') and any(w.startswith('a known yellowfin ground: a general area about 2 nm across') for w in s['why'][:3]) for s in bu), [(s['n'], s.get('lf'), s['why'][:3]) for s in bu])
            if port == 'Point Loma':
                check(f"the_outside_banks_the_coronados_and_the_mexican_side_are_candidates_from_{tag}_nm", all(n in names(U) for n in SDBANKS) and any(n in names(U)[:5] for n in SDBANKS), names(U)[:12])
        await done(un)
        # ---- F1: the water decides: a sharp break beside the Torrey Pines buoy lifts it (the break first, its ground lift of 0.3 after); the same break on 9 Mile Bank puts the bank above it
        tb = await page(brks=[B_TP], clear_brk=True); await fix(tb, t=70, noChl=True); T1, _ = await plan(tb, rng='30', port='Mission Bay'); await done(tb)
        tp1 = one(T1, 'Torrey Pines Outer buoy (46225)')
        nolift = [s for s in (T1 or {}).get('all', []) if not lf(s, 'brk') and not lf(s, 'cbrk') and not s.get('yfg')]
        check("a_sharp_break_beside_a_buoy_lifts_it_above_every_place_the_water_does_not_lift", tp1 and lf(tp1, 'brk') and near(lf(tp1, 'known'), .3) and 'temperature break' in tp1['why'][0]
              and all(tp1['sc'] > s['sc'] for s in nolift), (names(T1)[:5], tp1, [(s['n'], round(s['sc'], 2)) for s in nolift[:3]]))
        t2 = await page(brks=[B_TP, B_NINE], clear_brk=True); await fix(t2, t=70, noChl=True); T2, _ = await plan(t2, rng='30', port='Mission Bay'); await done(t2)
        check("the_same_break_on_a_bank_ranks_above_the_buoy", T2 and idx(T2, '9 Mile Bank (north end)') < idx(T2, 'Torrey Pines Outer buoy (46225)'), [(s['n'], round(s['sc'], 2)) for s in (T2 or {}).get('all', [])[:6]])

        # ---- F3: island shores under 400 ft count as coast for current, at full weight (Kyle, Dec 14, 7:39 AM); one 0.6 kn current everywhere
        ic = await page(); await fix(ic, curAt=[[33.4, -118.4, 120, uv(.6)]]); I1, ti = await plan(ic, 'Calico bass', '30', 'Long Beach'); await done(ic)
        isl = [s for s in (I1 or {}).get('all', []) if lf(s, 'ft') is not None and lf(s, 'ft') < 400 and (lf(s, 'main') or 0) > 5 and lf(s, 'shore') is not None and lf(s, 'shore') <= 5]
        check("island_shore_places_under_400_ft_get_the_full_current_lift", isl and all(near(lf(s, 'cur'), .6) for s in isl), [(s['n'], s.get('lf')) for s in isl[:5]])
        check("and_say_moving_water_helps_along_the_coast_not_counted_lightly", isl and all(any('moving water helps along the coast' in w for w in s['why']) and not any('counted lightly' in w for w in s['why']) for s in isl), [(s['n'], s['why']) for s in isl[:3]])
        deep = [s for s in (I1 or {}).get('all', []) if lf(s, 'ft') is not None and lf(s, 'ft') >= 400]
        check("deeper_than_400_ft_still_a_quarter", all(near(lf(s, 'cur'), .15) for s in deep), [(s['n'], s.get('lf')) for s in deep[:3]])

        # ---- F2: "Pelagics only when targeting pelagics" (Kyle, Dec 14, 7:39 AM): the counts-and-water blend behind Best bet's "Also worth a look"
        for tag, fish, pick, alts in (('a_prized_pelagic_leads', [('Yellowfin tuna', 30), ('Whitefish', 200), ('Rockfish', 150), ('Calico bass', 120), ('Bonito', 20)], 'Yellowfin tuna', ['Bonito']),
                                      ('best_bet_resolves_to_a_pelagic', [('Bonito', 400), ('Whitefish', 150), ('Calico bass', 100), ('Barracuda', 60)], 'Bonito', ['Barracuda'])):
            cp_ = await page(land=counts(fish)); await fix(cp_, t=70)
            if pick == 'Yellowfin tuna':
                await cp_.check('#planOffshore')
            C1, _ = await plan(cp_, 'best', '30', 'Point Loma'); await done(cp_)
            check(f"counts_blend_{tag}_the_others_named_are_pelagics_only", C1 and C1['pick'] == pick and C1['alts'] == alts, C1 and (C1['pick'], C1['alts']))
        cp_ = await page(land=counts([('Calico bass', 400), ('Whitefish', 150), ('Bonito', 100), ('Rockfish', 80)])); await fix(cp_, t=70); C2, _ = await plan(cp_, 'best', '30', 'Point Loma'); await done(cp_)
        check("counts_blend_for_a_fish_that_is_not_pelagic_is_unchanged", C2 and C2['pick'] == 'Calico bass' and C2['alts'][:1] == ['Whitefish'] and any(a not in PELAGIC for a in C2['alts']), C2 and (C2['pick'], C2['alts']))

        # ---- bluefin water is 58°F or warmer (Kyle, Dec 23, 2026: "Fix both"; it was 60), and the seabass tip never points at commercial boats
        bf_ = await page(clear_brk=True); say = {}
        for t in (57, 58, 59, 64, 74):
            await fix(bf_, t=t); B, _ = await plan(bf_, 'Bluefin tuna', '60'); say[t] = {s['n']: s for s in (B or {}).get('all', [])}
        both = sorted(set(say[57]) & set(say[58]) & set(say[59]) & set(say[64]) & set(say[74])); sc_ = lambda t: [round(say[t][n]['sc'], 3) for n in both]
        check("bluefin_at_58_and_59_scores_the_same_as_at_64", len(both) >= 3 and sc_(58) == sc_(64) and sc_(59) == sc_(64), {t: sc_(t)[:4] for t in say})
        check("bluefin_below_58_is_still_marked_down", len(both) >= 3 and all(a < b_ for a, b_ in zip(sc_(57), sc_(58))), {t: sc_(t)[:4] for t in say})
        check("bluefin_in_warm_water_is_still_not_marked_down", len(both) >= 3 and sc_(74) == sc_(64), {t: sc_(t)[:4] for t in say})
        await fix(bf_, t=62); _, tw = await plan(bf_, 'White seabass', '30'); await done(bf_)
        check("the_white_seabass_tip_says_squid_beds_and_never_squid_boats", 'near squid beds and kelp' in tw and not re.search(r"squid boat", tw, re.I), tw[:300])

        # the Bluefin view brightens the same water and its tip says so; a phone left on the view before this kept 61 to 67°F, and moves with it; a typed range (no view on) stays
        async def band(state=None, tap=None):
            c2 = await b.new_context(viewport={'width': 390, 'height': 844}); p2 = await c2.new_page(); p2.errs = []; pages.append(p2); p2.on("pageerror", lambda e: p2.errs.append(str(e)[:200]))
            await p2.route("**/sw.js", lambda r: r.abort()); await p2.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await p2.add_init_script("localStorage.setItem('sfc.test', '1');" + (f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'mode': 'temps', 'ov': 'temp', 'tBand': True, **state}))});" if state else ''))
            await enable_targets(p2)
            await p2.goto(BASE + "index.html#map"); await p2.wait_for_selector("body[data-ready='1']", timeout=60000)
            if tap: await p2.evaluate("k => document.querySelector(`[data-preset=\"${k}\"]`).click()", tap); await p2.wait_for_timeout(250)
            g = await p2.evaluate("({ r: [sfcT.S.tMin, sfcT.S.tMax], on: sfcT.S.tBand, pick: (sfcT.S.mq || {}).t, p: sfcT.S.preset, tip: document.querySelector('#tip').textContent })"); await c2.close(); return g
        g1, g2, g3, g4 = await asyncio.gather(band(tap='bluefin'), band({'preset': 'bluefin', 'tMin': 61, 'tMax': 67}), band({'preset': None, 'tMin': 61, 'tMax': 67}), band({'preset': 'opah', 'tMin': 60, 'tMax': 68}))
        check("the_bluefin_view_brightens_58_to_68_and_its_tip_says_so", g1['r'] == [58, 68] and g1['pick'] == [58, 68] and not g1['on'] and '58–68°F' in g1['tip'], g1)
        check("a_phone_left_on_the_old_bluefin_view_opens_at_58_to_68", g2['r'] == [58, 68] and g2['pick'] == [58, 68] and not g2['on'] and g2['p'] == 'bluefin' and '58–68°F' in g2['tip'], g2)
        check("a_typed_61_to_67_stays_as_typed_and_other_fish_keep_theirs", g3['r'] == [61, 67] and g4['r'] == [60, 68], (g3, g4))

        off = await page(patch=(r"planRules:\s*(?:true|!0)", "planRules:false")); Po, _ = await plan(off, rng='30'); await done(off)
        check("switch_off_no_rule_lifts_are_counted", Po and Po['all'] and all(s.get('lf') is None for s in Po['all']), Po and Po['all'][:2])

        allp = '\n'.join(seen)
        check("the_test_read_at_least_15_plans", len(seen) >= 15, len(seen))
        check("no_plan_text_says_go_no_go_or_safe", not words(allp, BANNED), words(allp, BANNED))
        check("no_plan_text_says_or_implies_where_boats_fished", not words(allp, FLEET), words(allp, FLEET))
        check("the_words_say_a_known_yellowfin_ground_never_yellowfin_tuna_ground", 'a known yellowfin ground' in allp and 'tuna ground' not in allp, re.findall(r"a known [a-z ]+ ground", allp)[:5])
        errs = [e for q in pages for e in q.errs]
        check("no_page_errors", not errs, errs[:3])
        await b.close()
    print('\n'.join(why)); print(f"{passes} passed, {len(fails)} failed"); print('ALL PASS' if not fails else 'FAILED: ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
